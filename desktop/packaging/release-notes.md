Recommendica Desktop {version}: write, convert and compile academic papers on your own computer. Papers are saved as files on disk. LaTeX projects are edited in place. Word and Markdown export keep equations, citations, cross-references and custom LaTeX.

## Downloads

| System | File | How to start it |
|---|---|---|
| macOS (Apple silicon) | `Recommendica-{version}-macOS-arm64.zip` | Unzip it and move **Recommendica.app** to Applications. |
| Windows (64-bit) | `Recommendica-{version}-Windows-x64.zip` | Unzip it and run `Recommendica\Recommendica.exe`. |
| Linux (x64) | `Recommendica-{version}-Linux-x64.tar.gz` | Extract it and run `Recommendica/Recommendica`. |

## Before you start

These builds are not signed or notarized yet:

- **macOS:** if the system says it cannot check the app, open **System Settings ▸ Privacy & Security** and choose **Open Anyway**. You can also run `xattr -dr com.apple.quarantine /Applications/Recommendica.app` in Terminal.
- **Windows:** if SmartScreen stops the app, choose **More info ▸ Run anyway**.
- **Linux:** if the window stays empty, start the app with `QTWEBENGINE_DISABLE_SANDBOX=1 ./Recommendica`.

Compiling needs a TeX installation: TeX Live, MacTeX or MiKTeX. Everything else works without one.

Papers are kept in `~/Recommendica`. The [desktop README](https://github.com/thirza258/recommendica/blob/main/desktop/README.md) describes what the app does and what it does not do yet.
