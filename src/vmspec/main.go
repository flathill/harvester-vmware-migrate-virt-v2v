// harvester-vmspec：Harvester の vm-import-controller が VM 定義の生成に使用する関数（GenerateVirtualMachine）を呼び出し、結果を出力する。
// vm-import-controller のコードは変更しない。値を決定する処理も、ここには実装しない。vCenter は参照だけ。クラスターには接続しない。
// 入力は標準入力の JSON：url・username・password・insecure・caCert・datacenter・import（VirtualMachineImport）。ファイルと引数では資格情報を扱わない。
package main

import (
	"context"
	"crypto/tls"
	"encoding/pem"
	"fmt"
	"io"
	"net"
	"os"
	"runtime/debug"
	"time"

	"github.com/sirupsen/logrus"
	"github.com/vmware/govmomi/vim25/soap"
	corev1 "k8s.io/api/core/v1"
	"sigs.k8s.io/yaml"

	migration "github.com/harvester/vm-import-controller/pkg/apis/migration.harvesterhci.io/v1beta1"
	"github.com/harvester/vm-import-controller/pkg/source/vmware"
)

func fail(where string, err error) {
	fmt.Fprintf(os.Stderr, "%s：%v\n", where, err)
	os.Exit(1)
}

// 証明書を検証する接続では、認証局の証明書を vm-import-controller の関数に渡す（省略すると、その関数は証明書を検証せずに接続する）
func caCert(host string) ([]byte, error) {
	if _, _, err := net.SplitHostPort(host); err != nil {
		host = net.JoinHostPort(host, "443")
	}
	c, err := tls.DialWithDialer(&net.Dialer{Timeout: 20 * time.Second}, "tcp", host, nil)
	if err != nil {
		return nil, err
	}
	defer c.Close()
	chain := c.ConnectionState().VerifiedChains[0]
	return pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: chain[len(chain)-1].Raw}), nil
}

type input struct {
	URL, Username, Password, CACert, Datacenter string
	Insecure                                    bool
	Import                                      migration.VirtualMachineImport
}

// 組み込んだ vm-import-controller のコードのバージョンと、Go のチェックサムの一覧（sum.golang.org）と照合できるハッシュ値
func version() string {
	if b, ok := debug.ReadBuildInfo(); ok {
		for _, d := range b.Deps {
			if d.Path == "github.com/harvester/vm-import-controller" && d.Replace == nil {
				return d.Path + " " + d.Version + " " + d.Sum
			}
		}
	}
	return "バージョンを特定できない"
}

func main() {
	if len(os.Args) == 2 && os.Args[1] == "--version" {
		fmt.Println(version())
		return
	}
	logrus.SetOutput(io.Discard) // vm-import-controller の関数は VM の全設定をログに出力する。機密情報を含む可能性があるため破棄する
	raw, err := io.ReadAll(os.Stdin)
	if err != nil {
		fail("入力を読み取れない", err)
	}
	var q input
	if err = yaml.UnmarshalStrict(raw, &q); err != nil {
		fail("入力の形式が不正", fmt.Errorf("JSON の項目を確認する")) // エラーメッセージへの資格情報の混入を防ぐため、元のメッセージは出力しない
	}
	in := q.Import
	u, err := soap.ParseURL(q.URL)
	if err != nil || u == nil {
		fmt.Fprintln(os.Stderr, "vCenter のアドレスの形式が不正")
		os.Exit(1)
	}
	user, pass := q.Username, q.Password
	if u.User != nil {
		if user == "" {
			user = u.User.Username()
		}
		if p, ok := u.User.Password(); ok && pass == "" {
			pass = p
		}
		u.User = nil
	}
	sec := &corev1.Secret{Data: map[string][]byte{"username": []byte(user), "password": []byte(pass)}}
	if q.CACert != "" {
		sec.Data["caCert"] = []byte(q.CACert)
	} else if !q.Insecure {
		if sec.Data["caCert"], err = caCert(u.Host); err != nil {
			fail("vCenter の証明書を確認できない", err)
		}
	}
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()
	c, err := vmware.NewClient(ctx, u.String(), q.Datacenter, sec)
	if err != nil {
		fail("vCenter に接続できない", err)
	}
	if in.Status.ImportedVirtualMachineName == "" {
		_ = c.SanitizeVirtualMachineImport(&in)
	}
	vm, err := c.GenerateVirtualMachine(&in)
	_ = c.Close() // 証明書のファイルがない場合もエラーを返す仕様のため、戻り値は無視する
	if err != nil {
		fail("定義を作成できない", err)
	}
	vm.APIVersion, vm.Kind = "kubevirt.io/v1", "VirtualMachine" // apiVersion と kind だけを補う。値は変更しない
	out, err := yaml.Marshal(vm)
	if err != nil {
		fail("定義を出力できない", err)
	}
	fmt.Printf("# %s\n%s", version(), out)
}
