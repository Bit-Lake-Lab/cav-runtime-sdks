package cavruntime

import (
	"archive/tar"
	"archive/zip"
	"compress/gzip"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path"
	"path/filepath"
	"runtime"
	"time"
)

// LibraryEnv names the environment variable that gives the runtime library's
// path. When it is set, the SDK loads that file and downloads nothing.
const LibraryEnv = "CAV_RUNTIME_LIBRARY"

// NoDownloadEnv, set to any value, stops the SDK from downloading the runtime
// library: it then has to be in the cache already or named by LibraryEnv.
const NoDownloadEnv = "CAV_RUNTIME_NO_DOWNLOAD"

// LibraryPath returns the runtime library the SDK loads, downloading it into
// the user's cache folder the first time (about 15 to 30 MB, checked against
// the SHA-256 built into the SDK). Open calls it; call it ahead of time to
// download the library before it is needed, for instance while installing.
func LibraryPath() (string, error) {
	if p := os.Getenv(LibraryEnv); p != "" {
		return p, nil
	}
	n, ok := natives[runtime.GOOS+"/"+runtime.GOARCH]
	if !ok {
		return "", fmt.Errorf("cav-runtime: no runtime library is published for %s/%s; build one and name it with %s",
			runtime.GOOS, runtime.GOARCH, LibraryEnv)
	}
	cache, err := os.UserCacheDir()
	if err != nil {
		return "", fmt.Errorf("cav-runtime: no cache folder to keep the runtime library in (%v); set %s", err, LibraryEnv)
	}
	dir := filepath.Join(cache, "cav-runtime-natives", RuntimeVersion, n.platform)
	lib := filepath.Join(dir, n.lib)
	stamp := filepath.Join(dir, n.lib+".sha256")
	if b, err := os.ReadFile(stamp); err == nil && string(b) == n.sha256 {
		if _, err := os.Stat(lib); err == nil {
			return lib, nil
		}
	}
	if os.Getenv(NoDownloadEnv) != "" {
		return "", fmt.Errorf("cav-runtime: the runtime library is not in %s and %s is set", dir, NoDownloadEnv)
	}
	if err := fetchNative(n, dir); err != nil {
		return "", err
	}
	return lib, nil
}

// fetchNative downloads n's archive, checks it and puts its library in dir.
func fetchNative(n nativeArchive, dir string) error {
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return fmt.Errorf("cav-runtime: %w", err)
	}
	tmp, err := os.CreateTemp(dir, ".download-*")
	if err != nil {
		return fmt.Errorf("cav-runtime: %w", err)
	}
	defer os.Remove(tmp.Name())
	defer tmp.Close()

	url := nativesURL + n.archive
	client := &http.Client{Timeout: 15 * time.Minute}
	resp, err := client.Get(url)
	if err != nil {
		return fmt.Errorf("cav-runtime: downloading the runtime library: %w", err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("cav-runtime: downloading %s: %s", url, resp.Status)
	}
	h := sha256.New()
	if _, err := io.Copy(io.MultiWriter(tmp, h), resp.Body); err != nil {
		return fmt.Errorf("cav-runtime: downloading %s: %w", url, err)
	}
	if got := hex.EncodeToString(h.Sum(nil)); got != n.sha256 {
		return fmt.Errorf("cav-runtime: %s has SHA-256 %s, expected %s", url, got, n.sha256)
	}
	if _, err := tmp.Seek(0, io.SeekStart); err != nil {
		return fmt.Errorf("cav-runtime: %w", err)
	}
	out, err := os.CreateTemp(dir, ".lib-*")
	if err != nil {
		return fmt.Errorf("cav-runtime: %w", err)
	}
	defer os.Remove(out.Name())
	if path.Ext(n.archive) == ".zip" {
		err = extractZip(tmp, n.lib, out)
	} else {
		err = extractTarGz(tmp, n.lib, out)
	}
	if cerr := out.Close(); err == nil {
		err = cerr
	}
	if err != nil {
		return fmt.Errorf("cav-runtime: %s: %w", n.archive, err)
	}
	if err := os.Chmod(out.Name(), 0o755); err != nil {
		return fmt.Errorf("cav-runtime: %w", err)
	}
	if err := os.Rename(out.Name(), filepath.Join(dir, n.lib)); err != nil {
		return fmt.Errorf("cav-runtime: %w", err)
	}
	return os.WriteFile(filepath.Join(dir, n.lib+".sha256"), []byte(n.sha256), 0o644)
}

var errNoLibrary = errors.New("the runtime library is not in the archive")

func extractTarGz(f *os.File, name string, out io.Writer) error {
	gz, err := gzip.NewReader(f)
	if err != nil {
		return err
	}
	defer gz.Close()
	tr := tar.NewReader(gz)
	for {
		hdr, err := tr.Next()
		if err == io.EOF {
			return errNoLibrary
		}
		if err != nil {
			return err
		}
		if hdr.Typeflag == tar.TypeReg && path.Base(hdr.Name) == name {
			_, err = io.Copy(out, tr)
			return err
		}
	}
}

func extractZip(f *os.File, name string, out io.Writer) error {
	st, err := f.Stat()
	if err != nil {
		return err
	}
	zr, err := zip.NewReader(f, st.Size())
	if err != nil {
		return err
	}
	for _, zf := range zr.File {
		if path.Base(zf.Name) != name || zf.FileInfo().IsDir() {
			continue
		}
		rc, err := zf.Open()
		if err != nil {
			return err
		}
		defer rc.Close()
		_, err = io.Copy(out, rc)
		return err
	}
	return errNoLibrary
}
