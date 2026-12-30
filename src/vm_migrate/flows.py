"""3つの機能：移行、完了後のクリーンアップ、失敗後のクリーンアップ。どの機能も、動作は1通り。条件を満たさない場合は、処理を行わずに理由と次の作業を表示する"""
import os, shutil, time
import checks, common as C, config, console, report, resources, source
from common import AFTER, DONE, FAILED, MOVE, REVIEW, RUNNING, Refuse, S_BOOT, S_CHECK, S_COMPARE, S_POWER, STAGES, Stop, UNDO, dur, gib
from console import say
from messages import join, name as label, t
from job import DETAIL, Job, RUNLOG, STATE, history, locked, save
from stages import CAUSES, FLOW, judge


def refused(cfg, r, name, op, e, number=""):
    """開始できない理由と、次の作業を表示する"""
    for i, (title, what, nexts) in enumerate(e.items):
        say(t("\nCannot start {op}: {title}\n", op=t("the migration") if op == MOVE else t("\"{name}\"", name=label(op)), title=title), "bad"); say(t("What happened"), "head"); [say(f"  {x}") for x in what.split("\n")]
        say(t("What to do next"), "next"); [say(f"  {k}. {x}" if not x.startswith("  ") else f"     {x.strip()}", "next") for k, x in enumerate(nexts, 1)]
    say(t("\nThis run did not create or change any resources.")); history(cfg, r, name, op, "not-started", str(e) + t(": ") + t(" / ").join(x[1] for x in e.items), number)


def migrate(cfg, path, target, r, chosen=None):
    """1台を移行する。chosen：画面で選択した（移行元の ID, ポートグループごとの VLAN ID）。終了コードを返す（0 完了、1 失敗、3 要確認）"""
    path = path.strip().rstrip("/"); name = path.rsplit("/", 1)[-1]; cfg = {"utcOffset": config.server_offset(), "utcOffsetEntered": False, **cfg}
    try:
        source.check_path(path); job = Job(cfg, path, r, target); name = job.name; job.src = chosen[0] if chosen else source.read(r, path, cfg, name)["id"]
        if chosen: config.remember(cfg, chosen[1])
        with locked(cfg, MOVE, path, job.src, name) as job.lock: return run(job)
    except Refuse as e: refused(cfg, r, name, MOVE, e); return 1
    except KeyboardInterrupt: say(t("\nThe migration was canceled. No resources were created or changed.")); history(cfg, r, name, MOVE, "cancelled", "Ctrl+C"); return 1
    finally: close(cfg, r)


def close(cfg, r):
    """記録を書き込み終え、一覧を再作成する"""
    if not r.folder: r.record_to(C.shared(cfg))
    r.flush(); console.end(); report.overview(cfg, r)


def run(job):
    """9工程を順に実行する。いずれの工程で停止した場合も、理由・現在の状態・次の作業を記録し、表示する"""
    bad = checks.leftovers(job.src, job.name, job.cfg, job.r); began = time.time(); stage = S_CHECK
    if bad: raise Refuse(*bad)
    try:
        s = judge(job)
        for stage, fn in FLOW:
            if stage != S_CHECK: job.head(stage); began = time.time()
            job.mark(stage, RUNNING); s = fn(job, s); sec = int(time.time() - began)
            job.mark(stage, REVIEW if job.review and stage in (S_BOOT, S_COMPARE) else DONE, seconds=sec, **({"reason": join(job.review)} if job.review else {})); job.say(t("  Done ({time})", time=dur(sec)), "good")
    except BaseException as e:
        if not job.st: raise          # 記録の開始前（リソースは未作成）
        why = t("Interrupted with Ctrl+C") if isinstance(e, KeyboardInterrupt) else str(e) if isinstance(e, Stop) else t("Unexpected error ({name}: {error})", name=type(e).__name__, error=e)
        job.mark(stage, FAILED, reason=job.r.redact(why), seconds=int(time.time() - began)); job.st["ended"] = C.now(); job.save(); stopped(job, stage, why); return 3 if job.st["vmCreated"] else 1
    job.st["ended"] = C.now(); job.save(); report.finished(job, s); history(job.cfg, job.r, job.name, MOVE, REVIEW if job.review else DONE, join(job.review), job.st["id"]); return 3 if job.review else 0


def stopped(job, stage, why):
    """停止時の表示：発生事象・現在の状態・次の作業"""
    st, say = job.st, job.say; made = st["vmCreated"]; k = f"{STAGES.index(stage) + 1}/{len(STAGES)} {label(stage)}"
    say(t("\n{vm}: {k}\n", vm=t("A problem occurred after the destination VM was created") if made else t("The migration failed"), k=k), "bad"); say(t("What happened"), "head"); [say(f"  {x}") for x in why.split("\n")]
    say(t("Current state"), "head")
    try: p = {"poweredOff": t("Powered off"), "poweredOn": t("Powered on")}.get(source.power(job.r, job.path), t("Power state unknown"))
    except (Stop, KeyboardInterrupt): p = t("Power state could not be read")
    say(t("  Source VM        {p}. Its data and settings were not changed", p=p))
    if made: say(t("  Destination VM   {namespace}/{name} was created. It may be running", namespace=job.cfg['namespace'], name=job.name))
    else: say(t("                   To use it again, an administrator starts it in vCenter\n  Destination VM   Not created"))
    try: left = [x["what"] for x in resources.cluster(st, job.r) if x["kind"] != resources.VM]
    except (Stop, KeyboardInterrupt): left = [t("Resources at the destination (not checked because the cluster cannot be reached)")]
    left = list(dict.fromkeys([x["what"] for x in resources.files(st)] + left)); say(t("  Remaining data   {left}", left=join(left) or t("None")))
    say(t("What to do next"), "next")
    if made: steps = [t("Do not start the source VM. Check the state and the console of the destination VM in the Harvester UI"), t("If there is no problem, run \"Clean up (completed)\""), t("To start over, an administrator deletes the destination VM and its disks in Harvester. Then run \"Clean up (completed)\" and \"Migrate\", in this order")]
    else: steps = [t("Fix the cause. Check the following for this stage:\n") + "\n".join(t("     - {value}", value=t(x)) for x in CAUSES[stage]) + t("\n     If you cannot find the cause, check 3_run.log and the logs in \"details\" in this folder:\n     {dir}", dir=job.dir)] + ([t("Run \"Clean up (failed)\"")] if left else []) + [t("Run \"Migrate\". It starts again from the beginning")]
    for i, x in enumerate(steps, 1): say(f"  {i}. {x}", "next")
    history(job.cfg, job.r, job.name, MOVE, REVIEW if made else FAILED, t("{k}: {why}", k=k, why=why), st["id"])


def cleanup(cfg, folder, op, runner_class, confirm):
    """2種類のクリーンアップ。confirm：削除対象の一覧を表示し、yes・1（再選択）・0 のいずれかを返す関数。再選択の場合だけ True を返す"""
    r = runner_class(cfg, True); st = C.read_json(os.path.join(folder, STATE)); name = st["name"]; n = st["id"]; note = lambda result, detail="": history(cfg, r, name, op, result, detail, n)
    try:
        with locked(cfg, op, st["path"], st["srcId"], name, id=n):
            console.attach(os.path.join(folder, RUNLOG)); r.record_to(os.path.join(folder, DETAIL)); st = C.read_json(os.path.join(folder, STATE)); items = targets(cfg, st, op, r)
            a = confirm(st, items) if items else "yes"
            if a == "1": note("cancelled", t("Selecting the VM again")); return True
            if a == "0": say(t("Nothing was deleted.")); note("cancelled", t("Entered 0")); return False
            bad = resources.remove(items, st, cfg, r, say)
            if bad:
                say(t("\n{bad} items deleted. {count} items could not be deleted.", bad=len(items) - len(bad), count=len(bad)), "bad"); say(t("What to do next\n  1. Check the reasons for \"Failed\" above. For example, a file may be open, permissions may be missing, or the cluster may be unreachable\n  2. Run \"{name}\" again. It deletes only the remaining items", name=label(op)), "next")
                note("partly-failed", join(t("{where} ({error})", where=x['where'], error=e) for x, e in bad)); return False
            st["cleaned"] = C.now(); save(folder, st)
            if not items: say(t("\nThere is nothing to delete.")); note("nothing"); return False
            note(DONE, join(x["where"] for x in items)); free = gib(shutil.disk_usage(cfg["ovaDir"]).free)
            say(t("\n{count} items deleted. The migration server has {free} free.", count=len(items), free=free) if op == AFTER else t("\n{count} items deleted. The state before the migration was restored.", count=len(items)), "good")
            say(t("What to do next\n  ") + (t("The migration of this VM is finished. Keep the source VM powered off") if op == AFTER else t("Fix the cause, and then run \"Migrate\"")), "next")
    except Refuse as e: refused(cfg, r, name, op, e, n)
    except Stop as e: say(t("\n\"{name}\" was stopped", name=label(op))); say(t("What happened"), "head"); say(f"  {e}"); say(t("What to do next\n  Check the connection to the cluster, and then run \"{name}\" again", name=label(op)), "next"); note(FAILED, str(e))
    except KeyboardInterrupt: say(t("\n\"{name}\" was stopped. If you run it again, only the remaining items are listed.", name=label(op))); note("aborted", "Ctrl+C")
    finally: close(cfg, r)
    return False


def targets(cfg, st, op, r):
    """クリーンアップの削除対象を返す。削除してはならない状態なら Refuse"""
    resources.same_target(st, cfg); made = st["vmCreated"]; ns = st["target"]["namespace"]
    if op == AFTER and not made: raise Refuse((t("This migration is not complete"), t("This migration stopped before the destination VM was created."), [t("To run it again, first run \"Clean up (failed)\"")]))
    if op == UNDO and made: raise Refuse((t("This migration has already created the destination VM"), t("This function does not delete anything, to protect disks that may have been used."), [t("To delete only the temporary files, run \"Clean up (completed)\""), t("To start over, an administrator deletes the destination VM and its disks in Harvester. Then run \"Clean up (completed)\" and \"Migrate\", in this order")]))
    obj = resources.cluster(st, r); vm, pvc, pod = ([x for x in obj if x["kind"] == k] for k in (resources.VM, resources.PVC, resources.POD)); items = resources.files(st) + pod
    if op == AFTER: return items
    if vm: raise Refuse((t("The destination VM exists"), t("VM: {where}. Nothing was deleted because it does not match the record.", where=vm[0]['where']), [t("An administrator checks the VM in Harvester, and deletes it manually if it is not needed")]))
    used = resources.users_of({x["name"] for x in pvc}, ns, {x["name"] for x in pod}, r) if pvc else []
    if used: raise Refuse((t("Another resource is using the destination disks"), t("Resources in use: {used}", used=join(used)), [t("An administrator checks the resources in use in Harvester")]))
    return items + pvc
