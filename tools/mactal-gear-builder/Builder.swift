import SwiftUI
import AppKit
import UniformTypeIdentifiers

struct BuilderGlass: ViewModifier {
    @ViewBuilder func body(content: Content) -> some View {
        #if compiler(>=6.2)
        if #available(macOS 26.0, *) {
            content.glassEffect(.clear, in: .rect(cornerRadius: 16))
        } else {
            content.background(.thinMaterial, in: RoundedRectangle(cornerRadius: 16))
        }
        #else
        content.background(.thinMaterial, in: RoundedRectangle(cornerRadius: 16))
        #endif
    }
}

struct WindowGlass: NSViewRepresentable {
    func makeNSView(context: Context) -> NSVisualEffectView {
        let view = NSVisualEffectView()
        view.material = .hudWindow
        view.blendingMode = .behindWindow
        view.state = .followsWindowActiveState
        DispatchQueue.main.async {
            guard let window = view.window else { return }
            window.isOpaque = false
            window.backgroundColor = .clear
            window.titlebarAppearsTransparent = true
        }
        return view
    }
    func updateNSView(_ view: NSVisualEffectView, context: Context) {}
}

struct FileSlot: View {
    let title: String
    let hint: String
    let folder: Bool
    @Binding var path: String
    @State private var hovering = false
    var body: some View {
        HStack {
            Image(systemName: folder ? "folder" : "doc").font(.title2)
            VStack(alignment: .leading, spacing: 4) {
                Text(title).font(.headline)
                Text(path.isEmpty ? hint : path).font(.caption)
                    .foregroundStyle(.secondary).lineLimit(2)
            }
            Spacer()
            Button("Choose…") {
                let p = NSOpenPanel()
                p.canChooseDirectories = folder
                p.canChooseFiles = !folder
                p.allowsMultipleSelection = false
                if p.runModal() == .OK, let u = p.url { path = u.path }
            }
        }
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 8).fill(hovering ? Color.accentColor.opacity(0.15) : Color.secondary.opacity(0.035)))
        .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(Color.secondary.opacity(0.5), style: StrokeStyle(lineWidth: 1, dash: [5, 4])))
        .onDrop(of: [.fileURL], isTargeted: $hovering) { providers in
            guard let p = providers.first else { return false }
            p.loadItem(forTypeIdentifier: UTType.fileURL.identifier, options: nil) { item, _ in
                let url = (item as? URL) ?? (item as? Data).flatMap { URL(dataRepresentation: $0, relativeTo: nil) }
                guard let url = url, url.isFileURL else { return }
                DispatchQueue.main.async {
                    var dir: ObjCBool = false
                    if FileManager.default.fileExists(atPath: url.path, isDirectory: &dir), dir.boolValue == folder { path = url.path }
                }
            }
            return true
        }
    }
}

final class Builder: ObservableObject {
    @Published var output = ""
    @Published var running = false
    @Published var status = "Ready"
    private var process: Process?
    func start(repo: String, work: String, target: String, keys: String, base: String, update: String, dlc: String, reuse: Bool, pcTextures: String, pcISO: String) {
        guard !running else { return }
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = "/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:/usr/local/share/dotnet:/usr/bin:/bin:/usr/sbin:/sbin:" + (env["PATH"] ?? "")
        env["PYTHONUNBUFFERED"] = "1"
        env["MGS4_PC_TEXTURES"] = pcTextures
        env["MGS4_PC_ISO"] = pcISO
        for (k,v) in ["MGS4_GUI":"1","MGS4_WORK":work,"MGS4_TARGET":target,"MGS4_KEYS":keys,"MGS4_BASE":base,"MGS4_UPDATE":update,"MGS4_DLC":dlc,"MGS4_REUSE":reuse ? "y" : "n"] { env[k] = v }
        let script = #"""
set -euo pipefail
echo "=== UPDATING BUILD SOURCES ==="
test "$(git branch --show-current)" = "mgs4-iOs-Mac-native" || { echo "Wrong repository branch"; exit 1; }
test -z "$(git status --porcelain --untracked-files=no)" || { echo "Local tracked changes detected; update manually."; exit 1; }
git pull --ff-only https://github.com/H3li03/nxnative.git mgs4-iOs-Mac-native
git submodule update --init --recursive
git log -1 --oneline
grep -q 'PC TEXTURE SELECTION' build_mgs4.sh || { echo "Outdated build script"; exit 1; }
exec /bin/bash ./build_mgs4.sh
"""#
        run(arguments: ["-c", script], directory: repo, env: env, activity: "Building", success: "Build complete")
    }

    func prepare(work: String, repo: String, completion: @escaping (Bool) -> Void) {
        guard !running else { return }
        var env = ProcessInfo.processInfo.environment
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:" + (env["PATH"] ?? "")
        let script = #"""
set -euo pipefail
repo="$1"
url="https://github.com/H3li03/nxnative.git"
branch="mgs4-iOs-Mac-native"
if [ -e "$repo" ] || [ -L "$repo" ]; then
    [ -d "$repo/.git" ] || { echo "Existing folder is not a Git checkout: $repo"; exit 1; }
    origin=$(git -C "$repo" remote get-url origin)
    case "$origin" in "$url"|https://github.com/H3li03/nxnative|git@github.com:H3li03/nxnative.git) ;; *) echo "Unexpected origin: $origin"; exit 1;; esac
    [ "$(git -C "$repo" branch --show-current)" = "$branch" ] || { echo "Wrong branch; select another project folder."; exit 1; }
    [ -z "$(git -C "$repo" status --porcelain --untracked-files=no)" ] || { echo "Local tracked changes detected; update manually."; exit 1; }
    git -C "$repo" pull --ff-only origin "$branch"
else
    git clone --progress --single-branch --branch "$branch" "$url" "$repo"
fi
git -C "$repo" submodule update --init --recursive --progress
git -C "$repo" log -1 --oneline
test -f "$repo/build_mgs4.sh"
"""#
        run(arguments: ["-c", script, "setup", repo], directory: work, env: env, activity: "Preparing project", success: "Project ready", completion: completion)
    }


    func prepareMGS1(work: String, repo: String, completion: @escaping (Bool) -> Void) {
        guard !running else { return }
        var env = ProcessInfo.processInfo.environment
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["PATH"] = "/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:" + (env["PATH"] ?? "")
        let script = #"""
set -euo pipefail
repo="$1"
url="https://github.com/H3li03/nxnative.git"
branch="mgs1-iOS-Mac-native"
if [ -e "$repo" ] || [ -L "$repo" ]; then
    [ -d "$repo/.git" ] || { echo "Existing folder is not a Git checkout: $repo"; exit 1; }
    origin=$(git -C "$repo" remote get-url origin)
    case "$origin" in "$url"|https://github.com/H3li03/nxnative|git@github.com:H3li03/nxnative.git) ;; *) echo "Unexpected origin: $origin"; exit 1;; esac
    [ "$(git -C "$repo" branch --show-current)" = "$branch" ] || { echo "Wrong branch; choose a different project folder."; exit 1; }
    [ -z "$(git -C "$repo" status --porcelain --untracked-files=no)" ] || { echo "Local tracked changes detected; update manually."; exit 1; }
    git -C "$repo" pull --ff-only origin "$branch"
else
    git clone --progress --single-branch --branch "$branch" "$url" "$repo"
fi
git -C "$repo" submodule update --init --recursive --progress
git -C "$repo" log -1 --oneline
test -f "$repo/scripts/build_ipa_from_nsp.py"
"""#
        run(arguments: ["-c", script, "setup", repo], directory: work, env: env,
            activity: "Preparing MGS1 project", success: "MGS1 project ready", completion: completion)
    }

    func startMGS1(repo: String, work: String, target: String, keys: String, base: String, update: String) {
        guard !running else { return }
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = "/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:/usr/local/share/dotnet:/usr/bin:/bin:/usr/sbin:/sbin:" + (env["PATH"] ?? "")
        env["PYTHONUNBUFFERED"] = "1"
        env["MGS1_WORK"] = work
        env["MGS1_KEYS"] = keys
        env["MGS1_BASE"] = base
        env["MGS1_UPDATE"] = update
        env["MGS1_TARGET"] = target
        let script = #"""
set -euo pipefail
repo="$PWD"
work="$MGS1_WORK"
test "$(git branch --show-current)" = "mgs1-iOS-Mac-native" || { echo "Wrong MGS1 repository branch"; exit 1; }
test -z "$(git status --porcelain --untracked-files=no)" || { echo "Local tracked changes detected; update manually."; exit 1; }
echo "=== UPDATING MGS1 SOURCES ==="
git pull --ff-only origin mgs1-iOS-Mac-native
git submodule update --init --recursive
git log -1 --oneline
test -f scripts/build_ipa_from_nsp.py
[ -f "$MGS1_BASE" ] && [ -f "$MGS1_KEYS" ] || { echo "Select a valid MGS1 NSP and prod.keys"; exit 1; }
[ -f "$MGS1_UPDATE" ] || { echo "Select the required MGS1 update NSP"; exit 1; }
[ "$MGS1_BASE" != "$MGS1_UPDATE" ] || { echo "Base and update must be different files"; exit 1; }
py="$repo/.venv/bin/python"
if [ ! -x "$py" ]; then
    if [ -x "$work/.venv/bin/python" ]; then py="$work/.venv/bin/python"
    elif command -v python3.14 >/dev/null 2>&1; then py="$(command -v python3.14)"
    else echo "Python 3.14 not found."; exit 1
    fi
fi
# Rebuild only a stale extractor, keeping the checked-out binary intact after this build.
nx="dm/tools/nx_extract_bin/nx_extract"
if [ -f dm/tools/nx_extract/Program.cs ] && [ -f dm/tools/nx_extract/nx_extract.csproj ]; then
    want=$(cat dm/tools/nx_extract/Program.cs dm/tools/nx_extract/nx_extract.csproj | shasum -a 256 | cut -c1-16)
    got=$("$nx" --source-sha 2>/dev/null || true)
    if [ "$got" != "$want" ]; then
        echo "=== REBUILDING NX_EXTRACT ($got -> $want) ==="
        command -v dotnet >/dev/null || { echo "Install Microsoft .NET SDK 10: brew install --cask dotnet-sdk"; exit 1; }
        backup=$(mktemp -d)
        cp -p "$nx" "$backup/nx_extract"
        restore_extractor() {
            cp -p "$backup/nx_extract" "$nx"
            rm -rf "$backup"
        }
        trap restore_extractor EXIT
        bash dm/tools/native_tools.sh nx_extract
        [ "$("$nx" --source-sha)" = "$want" ] || { echo "Extractor source check failed"; exit 1; }
    fi
fi
input="$work/.mactal-mgs1-input"
mkdir -p "$input" "$work/build"
if [ ! -f "$input/.mactal-owned" ]; then
    [ -z "$(ls -A "$input")" ] || { echo "Existing input folder is not managed by MacTal Gear"; exit 1; }
    touch "$input/.mactal-owned"
fi
stage_game_file() {
    local src="$1" stem="$2" ext
    ext=$(printf '%s' "${src##*.}" | tr '[:upper:]' '[:lower:]')
    case "$ext" in nsp|nsz) ;; *) echo "Unsupported game file extension: $ext"; exit 1;; esac
    for suffix in nsp nsz; do
        local dest="$input/$stem.$suffix"
        [ ! -e "$dest" ] || [ -L "$dest" ] || { echo "Refusing to overwrite unmanaged file: $dest"; exit 1; }
        rm -f "$dest"
    done
    ln -s "$src" "$input/$stem.$ext"
}
stage_game_file "$MGS1_BASE" MGS1-base
stage_game_file "$MGS1_UPDATE" MGS1-update
if [ "$MGS1_TARGET" = 1 ] || [ "$MGS1_TARGET" = 3 ]; then
    echo "=== BUILDING MGS1 FOR MACOS ==="
    "$py" scripts/build_ipa_from_nsp.py "$input" --keys "$MGS1_KEYS" --title-id 0100C1301A9C2000 --work-dir "$work/build" --provisional --keep-extracted --progress lines --platform mac-app --app-name "Metal Gear Solid" --no-prebake -o "$work/MGS1.app"
fi
if [ "$MGS1_TARGET" = 2 ] || [ "$MGS1_TARGET" = 3 ]; then
    echo "=== BUILDING MGS1 FOR IOS/IPADOS ==="
    "$py" scripts/build_ipa_from_nsp.py "$input" --keys "$MGS1_KEYS" --title-id 0100C1301A9C2000 --work-dir "$work/build" --provisional --keep-extracted --progress lines --platform ios --app-name "Metal Gear Solid" -o "$work/MGS1.ipa"
fi
echo "=== MGS1 BUILD FINISHED ==="
"""#
        run(arguments: ["-c", script], directory: repo, env: env,
            activity: "Building MGS1", success: "MGS1 build complete")
    }


    // MGS2 is a separate source checkout. Program 0 is the Konami collection menu;
    // its game.tsv packs Program 1 (the gameplay executable and its graphics fixups).
    func prepareMGS2(work: String, repo: String, completion: @escaping (Bool) -> Void) {
        guard !running else { return }
        var env = ProcessInfo.processInfo.environment
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["PATH"] = "/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:" + (env["PATH"] ?? "")
        let script = #"""
set -euo pipefail
repo="$1"
url="https://github.com/H3li03/nxnative.git"
branch="mgs2-iOS-Mac-native"
if [ -e "$repo" ] || [ -L "$repo" ]; then
    [ -d "$repo/.git" ] || { echo "Existing folder is not a Git checkout: $repo"; exit 1; }
    origin=$(git -C "$repo" remote get-url origin)
    case "$origin" in "$url"|https://github.com/H3li03/nxnative|git@github.com:H3li03/nxnative.git) ;; *) echo "Unexpected origin: $origin"; exit 1;; esac
    [ "$(git -C "$repo" branch --show-current)" = "$branch" ] || { echo "Wrong branch; choose a different project folder."; exit 1; }
    [ -z "$(git -C "$repo" status --porcelain --untracked-files=no)" ] || { echo "Local tracked changes detected; update manually."; exit 1; }
    git -C "$repo" pull --ff-only origin "$branch"
else
    git clone --progress --single-branch --branch "$branch" "$url" "$repo"
fi
git -C "$repo" submodule update --init --recursive --progress
git -C "$repo" log -1 --oneline
test -f "$repo/scripts/build_ipa_from_nsp.py"
test -f "$repo/dm/games/0100A4301AA0C000/game.tsv"
test -f "$repo/dm/games/0100A4301AA0C001/patches.py"
"""#
        run(arguments: ["-c", script, "setup", repo], directory: work, env: env,
            activity: "Preparing MGS2 project", success: "MGS2 project ready", completion: completion)
    }

    func startMGS2(repo: String, work: String, target: String, keys: String, base: String, update: String, dlc: String) {
        guard !running else { return }
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = "/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:/usr/local/share/dotnet:/usr/bin:/bin:/usr/sbin:/sbin:" + (env["PATH"] ?? "")
        env["PYTHONUNBUFFERED"] = "1"
        for (k, v) in [
            "MGS2_WORK": work, "MGS2_KEYS": keys, "MGS2_BASE": base,
            "MGS2_UPDATE": update, "MGS2_DLC": dlc, "MGS2_TARGET": target
        ] { env[k] = v }
        let script = #"""
set -euo pipefail
repo="$PWD"
work="$MGS2_WORK"
test "$(git branch --show-current)" = "mgs2-iOS-Mac-native" || { echo "Wrong MGS2 repository branch"; exit 1; }
test -z "$(git status --porcelain --untracked-files=no)" || { echo "Local tracked changes detected; update manually."; exit 1; }
echo "=== UPDATING MGS2 SOURCES ==="
git pull --ff-only origin mgs2-iOS-Mac-native
git submodule update --init --recursive
git log -1 --oneline
test -f scripts/build_ipa_from_nsp.py
test -f dm/games/0100A4301AA0C000/game.tsv
test -f dm/games/0100A4301AA0C001/patches.py
[ -f "$MGS2_BASE" ] && [ -f "$MGS2_UPDATE" ] && [ -f "$MGS2_KEYS" ] || { echo "Select base, update 2.1.0 and prod.keys"; exit 1; }
[ "$MGS2_BASE" != "$MGS2_UPDATE" ] || { echo "Base and update must be different files"; exit 1; }
[ -f "$MGS2_DLC" ] || { echo "Select the required MGS2 DLC NSP"; exit 1; }
[ "$MGS2_DLC" != "$MGS2_BASE" ] && [ "$MGS2_DLC" != "$MGS2_UPDATE" ] || { echo "DLC must be a different file"; exit 1; }
case "$MGS2_TARGET" in 1|2|3) ;; *) echo "Choose macOS, iOS or Both"; exit 1;; esac
py="$repo/.venv/bin/python"
if [ ! -x "$py" ]; then
    if [ -x "$work/.venv/bin/python" ]; then py="$work/.venv/bin/python"
    elif command -v python3.14 >/dev/null 2>&1; then py="$(command -v python3.14)"
    else echo "Python 3.14 not found."; exit 1
    fi
fi
# Rebuild only a stale extractor, keeping the checked-out binary intact after this build.
nx="dm/tools/nx_extract_bin/nx_extract"
if [ -f dm/tools/nx_extract/Program.cs ] && [ -f dm/tools/nx_extract/nx_extract.csproj ]; then
    want=$(cat dm/tools/nx_extract/Program.cs dm/tools/nx_extract/nx_extract.csproj | shasum -a 256 | cut -c1-16)
    got=$("$nx" --source-sha 2>/dev/null || true)
    if [ "$got" != "$want" ]; then
        echo "=== REBUILDING NX_EXTRACT ($got -> $want) ==="
        command -v dotnet >/dev/null || { echo "Install Microsoft .NET SDK 10: brew install --cask dotnet-sdk"; exit 1; }
        backup=$(mktemp -d)
        cp -p "$nx" "$backup/nx_extract"
        restore_extractor() {
            cp -p "$backup/nx_extract" "$nx"
            rm -rf "$backup"
        }
        trap restore_extractor EXIT
        bash dm/tools/native_tools.sh nx_extract
        [ "$("$nx" --source-sha)" = "$want" ] || { echo "Extractor source check failed"; exit 1; }
    fi
fi
input="$work/.mactal-mgs2-input"
mkdir -p "$input" "$work/build-mgs2"
if [ ! -f "$input/.mactal-owned" ]; then
    [ -z "$(ls -A "$input")" ] || { echo "Existing input folder is not managed by MacTal Gear"; exit 1; }
    touch "$input/.mactal-owned"
fi
stage_game_file() {
    local src="$1" stem="$2" ext
    ext=$(printf '%s' "${src##*.}" | tr '[:upper:]' '[:lower:]')
    case "$ext" in nsp|nsz) ;; *) echo "Unsupported game file extension: $ext"; exit 1;; esac
    for suffix in nsp nsz; do
        local dest="$input/$stem.$suffix"
        [ ! -e "$dest" ] || [ -L "$dest" ] || { echo "Refusing to overwrite unmanaged file: $dest"; exit 1; }
        rm -f "$dest"
    done
    ln -s "$src" "$input/$stem.$ext"
}
stage_game_file "$MGS2_BASE" MGS2-base
stage_game_file "$MGS2_UPDATE" MGS2-update
stage_game_file "$MGS2_DLC" MGS2-dlc
# Do not use --provisional: exact-version graphics fixes live in the registered gameplay profile.
# --program 0 packs the original Konami menu plus the MGS2 program 1.
if [ "$MGS2_TARGET" = 1 ] || [ "$MGS2_TARGET" = 3 ]; then
    echo "=== BUILDING MGS2 FOR MACOS (KONAMI MENU + GAME) ==="
    "$py" scripts/build_ipa_from_nsp.py "$input" --keys "$MGS2_KEYS" --title-id 0100A4301AA0C000 --program 0 --work-dir "$work/build-mgs2" --keep-extracted --progress lines --platform mac-app --app-name "Metal Gear Solid 2" --no-prebake -o "$work/MGS2.app"
fi
if [ "$MGS2_TARGET" = 2 ] || [ "$MGS2_TARGET" = 3 ]; then
    echo "=== BUILDING MGS2 FOR IOS/IPADOS (KONAMI MENU + GAME) ==="
    "$py" scripts/build_ipa_from_nsp.py "$input" --keys "$MGS2_KEYS" --title-id 0100A4301AA0C000 --program 0 --work-dir "$work/build-mgs2" --keep-extracted --progress lines --platform ios --app-name "Metal Gear Solid 2" -o "$work/MGS2.ipa"
fi
echo "=== MGS2 BUILD FINISHED ==="
"""#
        run(arguments: ["-c", script], directory: repo, env: env,
            activity: "Building MGS2", success: "MGS2 build complete")
    }

    private func run(arguments: [String], directory: String, env: [String:String], activity: String, success: String, completion: ((Bool) -> Void)? = nil) {
        let p = Process()
        let pipe = Pipe()
        p.executableURL = URL(fileURLWithPath: "/bin/bash")
        p.arguments = arguments
        p.currentDirectoryURL = URL(fileURLWithPath: directory)
        p.environment = env
        p.standardOutput = pipe
        p.standardError = pipe
        p.standardInput = FileHandle.nullDevice
        output = ""
        running = true
        status = activity + "…"
        process = p
        pipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil; return }
            let chunk = String(decoding: data, as: UTF8.self)
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.output += chunk
                if self.output.count > 300000 { self.output = String(self.output.suffix(250000)) }
            }
        }
        p.terminationHandler = { [weak self] task in
            DispatchQueue.main.async {
                self?.running = false
                self?.status = task.terminationStatus == 0 ? success : "\(activity) failed (exit \(task.terminationStatus))"
                self?.process = nil
                completion?(task.terminationStatus == 0)
            }
        }
        do { try p.run() } catch {
            pipe.fileHandleForReading.readabilityHandler = nil
            running = false
            status = "Could not start"
            output = error.localizedDescription
            process = nil
            completion?(false)
        }
    }
}

struct Console: NSViewRepresentable {
    let text: String
    func makeNSView(context: Context) -> NSScrollView {
        let scroll = NSTextView.scrollableTextView()
        let view = scroll.documentView as! NSTextView
        view.isEditable = false
        view.font = .monospacedSystemFont(ofSize: 11, weight: .regular)
        view.textColor = NSColor(srgbRed: 0.30, green: 1.0, blue: 0.46, alpha: 1)
        view.insertionPointColor = view.textColor
        view.textContainerInset = NSSize(width: 12, height: 12)
        view.drawsBackground = false
        scroll.drawsBackground = false
        return scroll
    }
    func updateNSView(_ scroll: NSScrollView, context: Context) {
        let view = scroll.documentView as! NSTextView
        if view.string != text {
            view.string = text
            view.scrollToEndOfDocument(nil)
        }
    }
}

struct MGS4BuilderView: View {
    let onBack: () -> Void
    @StateObject private var builder = Builder()
    @AppStorage("repo.v12") private var repo = ProcessInfo.processInfo.environment["MGS4_REPO"] ?? ""
    @AppStorage("work") private var work = NSHomeDirectory() + "/MGS4-Native"
    @AppStorage("keys") private var keys = ""
    @AppStorage("base") private var base = ""
    @AppStorage("update") private var update = ""
    @AppStorage("dlc") private var dlc = ""
    @AppStorage("target") private var target = "2"
    @AppStorage("pcISO") private var pcISO = ""
    @AppStorage("pcTextures") private var pcTextures = ""
    @State private var reuse = true
    @State private var confirm = false
    @State private var didPrompt = false
    @AppStorage("setupComplete.v12") private var setupComplete = false

    private func chooseProject() {
        let panel = NSOpenPanel()
        panel.title = "Select MGS4 project folder"
        panel.prompt = "Select folder"
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        panel.allowsMultipleSelection = false
        if panel.runModal() == .OK, let url = panel.url {
            let root = url.path
            let existing = ["nxnative-v1.2"].map { url.appendingPathComponent($0).path }.first { FileManager.default.fileExists(atPath: $0 + "/.git") }
            let destination = existing ?? url.appendingPathComponent("nxnative-v1.2").path
            builder.prepare(work: root, repo: destination) { ok in
                if ok { work = root; repo = destination; setupComplete = true }
            }
        }
    }
    var valid: Bool {
        FileManager.default.fileExists(atPath: repo + "/build_mgs4.sh") &&
        !work.isEmpty && (pcISO.isEmpty || pcTextures.isEmpty) && [keys,base,update,dlc].allSatisfy {
            var dir: ObjCBool = false
            return FileManager.default.fileExists(atPath: $0, isDirectory: &dir) && !dir.boolValue
        }
    }
    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Image(systemName: "gamecontroller.fill").font(.largeTitle)
                Text("MGS4 Native Builder").font(.largeTitle.bold())
                Spacer()
                Button("Back to games") { onBack() }.disabled(builder.running)
            }.padding(16).modifier(BuilderGlass())
            Text("Build native macOS and iPadOS applications from your own game files.").foregroundStyle(.secondary)
            HSplitView {
                ScrollView {
                    VStack(alignment: .leading, spacing: 10) {
                        Button("Select project folder & download sources…") { chooseProject() }
                        Button("Update repository") {
                            builder.prepare(work: work, repo: repo) { ok in if ok { setupComplete = true } }
                        }.disabled(repo.isEmpty || !FileManager.default.fileExists(atPath: repo + "/.git"))
                        FileSlot(title: "Repository", hint: "Set automatically by project setup", folder: true, path: $repo)
                        FileSlot(title: "Workspace", hint: "Project output folder", folder: true, path: $work)
                        FileSlot(title: "Production keys", hint: "Drop prod.keys", folder: false, path: $keys)
                        FileSlot(title: "Base game", hint: "Drop base NSP", folder: false, path: $base)
                        FileSlot(title: "Update v393216", hint: "Drop update NSP", folder: false, path: $update)
                        FileSlot(title: "Multilingual DLC", hint: "Drop multilingual NSP", folder: false, path: $dlc)
                        FileSlot(title: "PC textures (optional)", hint: "Select extracted MGS4 folder", folder: true, path: $pcTextures)
                        FileSlot(title: "PC base ISO (optional)", hint: "Select ISO instead of extracted folder", folder: false, path: $pcISO)
                        Button("Use Switch textures only") { pcTextures = ""; pcISO = "" }
                        Picker("Target", selection: $target) {
                            Text("macOS").tag("1")
                            Text("iOS / iPadOS").tag("2")
                            Text("Both").tag("3")
                        }.pickerStyle(.segmented)
                        Toggle("Reuse existing game and DLC dumps", isOn: $reuse)
                        Text("Existing applications are backed up. Existing dumps are protected.").font(.caption).foregroundStyle(.secondary)
                    }.padding(4).disabled(builder.running)
                }.frame(minWidth: 340, idealWidth: 390)
                VStack(alignment: .leading) {
                    HStack {
                        Label("BUILD CONSOLE", systemImage: "terminal").font(.system(.headline, design: .monospaced))
                            .foregroundStyle(Color(red: 0.30, green: 1.0, blue: 0.46))
                        Spacer()
                        Button("Copy log") { NSPasteboard.general.clearContents(); NSPasteboard.general.setString(builder.output, forType: .string) }
                    }
                    Console(text: builder.output)
                        .background(Color(red: 0.015, green: 0.045, blue: 0.025).opacity(0.94), in: RoundedRectangle(cornerRadius: 10))
                        .overlay(RoundedRectangle(cornerRadius: 10).strokeBorder(Color.green.opacity(0.35), lineWidth: 1))
                        .clipShape(RoundedRectangle(cornerRadius: 10))
                    HStack {
                        if builder.running { ProgressView().controlSize(.small) }
                        Text(builder.status)
                        Spacer()
                        Button("Open workspace") { NSWorkspace.shared.open(URL(fileURLWithPath: work)) }
                        Button("Build") { confirm = true }.keyboardShortcut(.defaultAction).disabled(!valid || builder.running)
                    }
                }.padding(12).modifier(BuilderGlass()).frame(minWidth: 420)
            }
        }.padding(20).frame(minWidth: 850, minHeight: 640)
        .background { WindowGlass().ignoresSafeArea() }
        .onAppear {
            if !didPrompt && (!setupComplete || !FileManager.default.fileExists(atPath: repo + "/build_mgs4.sh")) {
                didPrompt = true
                DispatchQueue.main.async { chooseProject() }
            }
        }
        .confirmationDialog("Start build? Existing outputs will be backed up.", isPresented: $confirm, titleVisibility: .visible) {
            Button("Start build") { builder.start(repo: repo, work: work, target: target, keys: keys, base: base, update: update, dlc: dlc, reuse: reuse, pcTextures: pcTextures, pcISO: pcISO) }
            Button("Cancel", role: .cancel) {}
        }
    }
}



struct MGS1BuilderView: View {
    let onBack: () -> Void
    @StateObject private var builder = Builder()
    @AppStorage("mactal.mgs1.repo") private var repo = ""
    @AppStorage("mactal.mgs1.work") private var work = NSHomeDirectory() + "/MGS1-Native"
    @AppStorage("mactal.mgs1.keys") private var keys = ""
    @AppStorage("mactal.mgs1.base") private var base = ""
    @AppStorage("mactal.mgs1.update") private var update = ""
    @AppStorage("mactal.mgs1.target") private var target = "1"
    @AppStorage("mactal.mgs1.setup") private var setupComplete = false
    @State private var confirm = false
    @State private var didPrompt = false

    private func chooseProject() {
        let panel = NSOpenPanel()
        panel.title = "Select MGS1 project folder"
        panel.prompt = "Select folder"
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        panel.allowsMultipleSelection = false
        if panel.runModal() == .OK, let url = panel.url {
            let root = url.path
            let destination = url.appendingPathComponent("nxnative").path
            builder.prepareMGS1(work: root, repo: destination) { ok in
                if ok { work = root; repo = destination; setupComplete = true }
            }
        }
    }

    private func validFile(_ path: String, ext: String? = nil) -> Bool {
        var dir: ObjCBool = false
        guard FileManager.default.fileExists(atPath: path, isDirectory: &dir), !dir.boolValue else { return false }
        let suffix = URL(fileURLWithPath: path).pathExtension.lowercased()
        return ext == nil || suffix == ext || (ext == "nsp" && suffix == "nsz")
    }

    private var validationMessage: String? {
        if work.isEmpty { return "Select a workspace folder." }
        if !validFile(keys) { return "Select prod.keys." }
        if !validFile(base, ext: "nsp") { return "Select MGS1 base (NSP or NSZ)." }
        if !validFile(update, ext: "nsp") { return "Select MGS1 update (NSP or NSZ)." }
        if base == update { return "Select distinct game files." }
        return nil
    }
    private var valid: Bool { validationMessage == nil }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Image(systemName: "gamecontroller.fill").font(.largeTitle)
                Text("MGS1 Native Builder").font(.largeTitle.bold())
                Spacer()
                Button("Back to games") { onBack() }.disabled(builder.running)
            }.padding(16).modifier(BuilderGlass())
            Text("Build native macOS and iOS/iPadOS applications using your MGS1 game files.")
                .foregroundStyle(.secondary)
            HSplitView {
                ScrollView {
                    VStack(alignment: .leading, spacing: 10) {
                        Button("Select project folder & download sources…") { chooseProject() }
                        Button("Update repository") {
                            builder.prepareMGS1(work: work, repo: repo) { ok in
                                if ok { setupComplete = true }
                            }
                        }.disabled(repo.isEmpty || !FileManager.default.fileExists(atPath: repo + "/.git"))
                        FileSlot(title: "Repository", hint: "MGS1 branch, set automatically", folder: true, path: $repo)
                        FileSlot(title: "Workspace", hint: "MGS1 build outputs", folder: true, path: $work)
                        FileSlot(title: "Production keys", hint: "Choose your prod.keys", folder: false, path: $keys)
                        FileSlot(title: "MGS1 base game", hint: "Choose your MGS1 NSP or NSZ", folder: false, path: $base)
                        FileSlot(title: "MGS1 update", hint: "Choose the MGS1 update NSP or NSZ", folder: false, path: $update)
                        Picker("Target", selection: $target) {
                            Text("macOS").tag("1")
                            Text("iOS / iPadOS").tag("2")
                            Text("Both").tag("3")
                        }.pickerStyle(.segmented)
                        Text("Original / HD (4×) is selected in the built game's launcher. Shader corrections are generated during the regular game build.")
                            .font(.caption).foregroundStyle(.secondary)
                        Text("MGS1 uses its own source branch and workspace; MGS4 settings and files are separate.")
                            .font(.caption).foregroundStyle(.secondary)
                    }.padding(4).disabled(builder.running)
                }.frame(minWidth: 340, idealWidth: 390)
                VStack(alignment: .leading) {
                    HStack {
                        Label("BUILD CONSOLE", systemImage: "terminal")
                            .font(.system(.headline, design: .monospaced))
                            .foregroundStyle(Color(red: 0.30, green: 1.0, blue: 0.46))
                        Spacer()
                        Button("Copy log") {
                            NSPasteboard.general.clearContents()
                            NSPasteboard.general.setString(builder.output, forType: .string)
                        }
                    }
                    Console(text: builder.output)
                        .background(Color(red: 0.015, green: 0.045, blue: 0.025).opacity(0.94), in: RoundedRectangle(cornerRadius: 10))
                        .overlay(RoundedRectangle(cornerRadius: 10).strokeBorder(Color.green.opacity(0.35), lineWidth: 1))
                        .clipShape(RoundedRectangle(cornerRadius: 10))
                    HStack {
                        if builder.running { ProgressView().controlSize(.small) }
                        Text(builder.status)
                        if !builder.running, let reason = validationMessage {
                            Text(reason).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                        }
                        Spacer()
                        Button("Open workspace") {
                            if FileManager.default.fileExists(atPath: work) {
                                NSWorkspace.shared.open(URL(fileURLWithPath: work))
                            }
                        }
                        Button("Build") { confirm = true }
                            .keyboardShortcut(.defaultAction).disabled(!valid || builder.running)
                    }
                }.padding(12).modifier(BuilderGlass()).frame(minWidth: 420)
            }
        }
        .padding(20).frame(minWidth: 850, minHeight: 640)
        .background { WindowGlass().ignoresSafeArea() }
        .onAppear {
            if !didPrompt && (!setupComplete || !FileManager.default.fileExists(atPath: repo + "/scripts/build_ipa_from_nsp.py")) {
                didPrompt = true
                DispatchQueue.main.async { chooseProject() }
            }
        }
        .confirmationDialog("Build MGS1? Existing outputs may be replaced.", isPresented: $confirm, titleVisibility: .visible) {
            Button("Start build") {
                let root = work
                do {
                    try FileManager.default.createDirectory(atPath: root, withIntermediateDirectories: true)
                } catch {
                    builder.output = error.localizedDescription
                    return
                }
                let destination = repo.isEmpty ? URL(fileURLWithPath: root).appendingPathComponent("nxnative").path : repo
                builder.prepareMGS1(work: root, repo: destination) { ok in
                    if ok {
                        repo = destination
                        setupComplete = true
                        builder.startMGS1(repo: destination, work: root, target: target, keys: keys, base: base, update: update)
                    }
                }
            }
            Button("Cancel", role: .cancel) {}
        }
    }
}


struct MGS2BuilderView: View {
    let onBack: () -> Void
    @StateObject private var builder = Builder()
    @AppStorage("mactal.mgs2.repo") private var repo = ""
    @AppStorage("mactal.mgs2.work") private var work = NSHomeDirectory() + "/MGS2-Native"
    @AppStorage("mactal.mgs2.keys") private var keys = ""
    @AppStorage("mactal.mgs2.base") private var base = ""
    @AppStorage("mactal.mgs2.update") private var update = ""
    @AppStorage("mactal.mgs2.dlc") private var dlc = ""
    @AppStorage("mactal.mgs2.target") private var target = "1"
    @AppStorage("mactal.mgs2.setup") private var setupComplete = false
    @State private var confirm = false
    @State private var didPrompt = false

    private func chooseProject() {
        let panel = NSOpenPanel()
        panel.title = "Select MGS2 project folder"
        panel.prompt = "Select folder"
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        panel.allowsMultipleSelection = false
        if panel.runModal() == .OK, let url = panel.url {
            let root = url.path
            // A dedicated checkout prevents collisions with MGS1 and MGS4 source branches.
            let destination = url.appendingPathComponent("nxnative-mgs2").path
            builder.prepareMGS2(work: root, repo: destination) { ok in
                if ok { work = root; repo = destination; setupComplete = true }
            }
        }
    }

    private func validFile(_ path: String, ext: String? = nil) -> Bool {
        var dir: ObjCBool = false
        guard FileManager.default.fileExists(atPath: path, isDirectory: &dir), !dir.boolValue else { return false }
        let suffix = URL(fileURLWithPath: path).pathExtension.lowercased()
        return ext == nil || suffix == ext || (ext == "nsp" && suffix == "nsz")
    }

    private var validationMessage: String? {
        if work.isEmpty || !FileManager.default.fileExists(atPath: work) { return "Select a workspace folder." }
        if !FileManager.default.fileExists(atPath: repo + "/scripts/build_ipa_from_nsp.py") { return "Select project folder & download sources, or choose the correct repository." }
        if !validFile(keys) { return "Select prod.keys." }
        if !validFile(base, ext: "nsp") { return "Select MGS2 base (NSP or NSZ)." }
        if !validFile(update, ext: "nsp") { return "Select MGS2 update (NSP or NSZ)." }
        if !validFile(dlc, ext: "nsp") { return "Select MGS2 dlc (NSP or NSZ)." }
        if base == update || dlc == base || dlc == update { return "Select distinct game files." }
        return nil
    }
    private var valid: Bool { validationMessage == nil }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Image(systemName: "gamecontroller.fill").font(.largeTitle)
                Text("MGS2 Native Builder").font(.largeTitle.bold())
                Spacer()
                Button("Back to games") { onBack() }.disabled(builder.running)
            }.padding(16).modifier(BuilderGlass())
            Text("Build native macOS and iOS/iPadOS applications using your MGS2 Master Collection files.")
                .foregroundStyle(.secondary)
            HSplitView {
                ScrollView {
                    VStack(alignment: .leading, spacing: 10) {
                        Button("Select project folder & download sources…") { chooseProject() }
                        Button("Update repository") {
                            builder.prepareMGS2(work: work, repo: repo) { ok in
                                if ok { setupComplete = true }
                            }
                        }.disabled(repo.isEmpty || !FileManager.default.fileExists(atPath: repo + "/.git"))
                        FileSlot(title: "Repository", hint: "MGS2 branch, set automatically", folder: true, path: $repo)
                        FileSlot(title: "Workspace", hint: "MGS2 build outputs", folder: true, path: $work)
                        FileSlot(title: "Production keys", hint: "Choose your prod.keys", folder: false, path: $keys)
                        FileSlot(title: "MGS2 base game", hint: "Choose your MGS2 base NSP or NSZ", folder: false, path: $base)
                        FileSlot(title: "MGS2 update 2.1.0 (required)", hint: "Choose the MGS2 v720896 update NSP or NSZ", folder: false, path: $update)
                        FileSlot(title: "MGS2 DLC", hint: "Choose the required DLC NSP or NSZ", folder: false, path: $dlc)
                        Picker("Target", selection: $target) {
                            Text("macOS").tag("1")
                            Text("iOS / iPadOS").tag("2")
                            Text("Both").tag("3")
                        }.pickerStyle(.segmented)
                        Text("The original Konami collection menu (program 0) launches MGS2 (program 1). Graphics patches for MGS2 2.1.0 are selected in the built app's launcher.")
                            .font(.caption).foregroundStyle(.secondary)
                        Text("MGS2 uses its own source branch and build cache. Other games and builder settings are unchanged.")
                            .font(.caption).foregroundStyle(.secondary)
                    }.padding(4).disabled(builder.running)
                }.frame(minWidth: 340, idealWidth: 390)
                VStack(alignment: .leading) {
                    HStack {
                        Label("BUILD CONSOLE", systemImage: "terminal")
                            .font(.system(.headline, design: .monospaced))
                            .foregroundStyle(Color(red: 0.30, green: 1.0, blue: 0.46))
                        Spacer()
                        Button("Copy log") {
                            NSPasteboard.general.clearContents()
                            NSPasteboard.general.setString(builder.output, forType: .string)
                        }
                    }
                    Console(text: builder.output)
                        .background(Color(red: 0.015, green: 0.045, blue: 0.025).opacity(0.94), in: RoundedRectangle(cornerRadius: 10))
                        .overlay(RoundedRectangle(cornerRadius: 10).strokeBorder(Color.green.opacity(0.35), lineWidth: 1))
                        .clipShape(RoundedRectangle(cornerRadius: 10))
                    HStack {
                        if builder.running { ProgressView().controlSize(.small) }
                        Text(builder.status)
                        if !builder.running, let reason = validationMessage {
                            Text(reason).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                        }
                        Spacer()
                        Button("Open workspace") {
                            if FileManager.default.fileExists(atPath: work) {
                                NSWorkspace.shared.open(URL(fileURLWithPath: work))
                            }
                        }
                        Button("Build") { confirm = true }
                            .keyboardShortcut(.defaultAction).disabled(!valid || builder.running)
                    }
                }.padding(12).modifier(BuilderGlass()).frame(minWidth: 420)
            }
        }
        .padding(20).frame(minWidth: 850, minHeight: 640)
        .background { WindowGlass().ignoresSafeArea() }
        .onAppear {
            if !didPrompt && (!setupComplete || !FileManager.default.fileExists(atPath: repo + "/scripts/build_ipa_from_nsp.py")) {
                didPrompt = true
                DispatchQueue.main.async { chooseProject() }
            }
        }
        .confirmationDialog("Build MGS2 with Konami menu and gameplay program? Existing outputs may be replaced.", isPresented: $confirm, titleVisibility: .visible) {
            Button("Start build") {
                builder.startMGS2(repo: repo, work: work, target: target, keys: keys, base: base, update: update, dlc: dlc)
            }
            Button("Cancel", role: .cancel) {}
        }
    }
}

struct MacTalGearHome: View {
    @State private var selected = ""
    @State private var wipGame = ""
    @State private var showingWIP = false
    private let games: [(key: String, title: String, status: String)] = [
        ("mgs1", "METAL GEAR SOLID", "macOS / iOS"),
        ("mgs2", "METAL GEAR SOLID 2", "macOS / iOS"),
        ("mgs3", "METAL GEAR SOLID 3", "Working in progress"),
        ("mgs4", "METAL GEAR SOLID 4", "macOS / iOS"),
        ("peacewalker", "METAL GEAR SOLID: PEACE WALKER", "Working in progress")
    ]
    var body: some View {
        Group {
            if selected == "mgs4" {
                MGS4BuilderView(onBack: { selected = "" })
            } else if selected == "mgs1" {
                MGS1BuilderView(onBack: { selected = "" })
            } else if selected == "mgs2" {
                MGS2BuilderView(onBack: { selected = "" })
            } else {
                VStack(spacing: 18) {
                    VStack(spacing: 8) {
                        Image(nsImage: NSApplication.shared.applicationIconImage)
                            .resizable()
                            .interpolation(.high)
                            .scaledToFit()
                            .frame(width: 72, height: 72)
                            .accessibilityHidden(true)
                        Text("MacTal Gear Builder 1.1").font(.system(size: 30, weight: .bold))
                        Text("SELECT YOUR GAME").font(.system(.headline, design: .monospaced))
                            .foregroundStyle(.secondary)
                    }.frame(maxWidth: .infinity).padding(20).modifier(BuilderGlass())
                    ForEach(games.indices, id: \.self) { i in
                        let game = games[i]
                        Button {
                            if game.key == "mgs1" || game.key == "mgs2" || game.key == "mgs4" {
                                selected = game.key
                            } else {
                                wipGame = game.title
                                showingWIP = true
                            }
                        } label: {
                            HStack {
                                Image(systemName: game.status == "Working in progress" ? "hammer" : "gamecontroller")
                                    .font(.title2).frame(width: 38)
                                VStack(alignment: .leading, spacing: 4) {
                                    Text(game.title).font(.headline)
                                    Text(game.status).font(.caption).foregroundStyle(.secondary)
                                }
                                Spacer()
                                Image(systemName: "chevron.right").foregroundStyle(.secondary)
                            }.padding(16)
                        }.buttonStyle(.plain).modifier(BuilderGlass())
                    }
                    Spacer(minLength: 0)
                    Text("Use only your own game files and production keys.")
                        .font(.caption).foregroundStyle(.secondary)
                }.padding(24).frame(minWidth: 850, minHeight: 640)
                .background { WindowGlass().ignoresSafeArea() }
                .alert("Working in progress", isPresented: $showingWIP) {
                    Button("OK") { selected = "" }
                } message: { Text(wipGame + " is not available yet.") }
            }
        }
    }
}

@main struct MacTalGearBuilderApp: App {
    var body: some Scene { WindowGroup { MacTalGearHome() } }
}
