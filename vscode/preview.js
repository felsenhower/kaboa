const crypto = require("crypto");
const path = require("path");
const vscode = require("vscode");
const { run } = require("./compile");

const VIEW_TYPE = "kaboa.preview";
// Typing in bursts renders once, shortly after the last keystroke.
const DELAY_MS = 150;

// By document URI.
const previews = new Map();
let output;

function compileCommand(extraArgs) {
  const [command, ...args] = vscode.workspace
    .getConfiguration("kaboa")
    .get("compile.command");
  return [command, [...args, ...extraArgs]];
}

/** The directory of the file, where `kaboa` looks for `kaboa.yaml` and images. */
function workingDirectory(document) {
  if (document.uri.scheme === "file") {
    return path.dirname(document.uri.fsPath);
  }
  return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
}

function startFailure(error, command) {
  if (error.code === "ENOENT") {
    return (
      `Could not run \`${command}\`.\n` +
      "Install Kaboa (`uv tool install kaboa`) or set `kaboa.compile.command`."
    );
  }
  return `Could not run \`${command}\`: ${error.message}`;
}

function shell(webview) {
  const nonce = crypto.randomBytes(16).toString("hex");
  // The recipe's HTML is not trusted: it is shown in a frame that cannot run
  // scripts, but it may use the styles and images that the webview allows.
  const csp = [
    "default-src 'none'",
    `img-src ${webview.cspSource} https: data:`,
    `font-src ${webview.cspSource} https:`,
    "style-src 'unsafe-inline'",
    `script-src 'nonce-${nonce}'`,
  ].join("; ");
  return `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${csp}">
<style>
  html, body { height: 100%; margin: 0; padding: 0; }
  body { display: flex; flex-direction: column; }
  #error {
    display: none; margin: 0; padding: 0.5em 0.75em; white-space: pre-wrap;
    font-family: var(--vscode-editor-font-family, monospace);
    color: var(--vscode-foreground);
    background: var(--vscode-inputValidation-errorBackground);
    border-bottom: 1px solid var(--vscode-inputValidation-errorBorder);
  }
  /* The page is made for a light background. */
  #frame { flex: 1; width: 100%; border: 0; background: #fff; }
</style>
</head>
<body>
<pre id="error"></pre>
<iframe id="frame" sandbox="allow-same-origin"></iframe>
<script nonce="${nonce}">
  const vscode = acquireVsCodeApi();
  const frame = document.getElementById("frame");
  const error = document.getElementById("error");
  window.addEventListener("message", ({ data }) => {
    if (data.type === "html") {
      error.style.display = "none";
      // Keep the scroll position when the page is replaced.
      const y = frame.contentWindow ? frame.contentWindow.scrollY : 0;
      frame.addEventListener(
        "load",
        () => frame.contentWindow.scrollTo(0, y),
        { once: true },
      );
      frame.srcdoc = data.html;
    } else if (data.type === "error") {
      // The last good page stays below the message.
      error.textContent = data.message;
      error.style.display = "block";
    }
  });
  vscode.postMessage({ type: "ready" });
</script>
</body>
</html>`;
}

class Preview {
  constructor(document, column, preserveFocus) {
    this.document = document;
    this.disposed = false;
    this.lastHtml = undefined;
    this.running = undefined;
    this.timer = undefined;

    const directory = workingDirectory(document);
    const roots = (vscode.workspace.workspaceFolders ?? []).map((f) => f.uri);
    if (directory) {
      roots.push(vscode.Uri.file(directory));
    }
    this.panel = vscode.window.createWebviewPanel(
      VIEW_TYPE,
      `Preview ${path.basename(document.fileName)}`,
      { viewColumn: column, preserveFocus },
      { enableScripts: true, localResourceRoots: roots },
    );
    this.panel.webview.html = shell(this.panel.webview);
    // Sent whenever the webview has loaded, also after it was hidden.
    this.panel.webview.onDidReceiveMessage((message) => {
      if (message.type === "ready") {
        if (this.lastHtml !== undefined) {
          this.post({ type: "html", html: this.lastHtml });
        }
        this.refresh();
      }
    });
    this.panel.onDidDispose(() => this.dispose());
  }

  post(message) {
    this.panel.webview.postMessage(message);
  }

  schedule() {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.refresh(), DELAY_MS);
  }

  /** Pipes the whole buffer through `kaboa compile -f html - -`. */
  async refresh() {
    if (this.disposed) {
      return;
    }
    this.running?.cancel();
    const [command, args] = compileCommand(["-f", "html", "-", "-"]);
    const job = run(command, args, {
      cwd: workingDirectory(this.document),
      input: this.document.getText(),
    });
    this.running = job;
    const result = await job.result;
    if (this.running !== job || this.disposed) {
      return;
    }
    this.running = undefined;
    if (result.error) {
      this.post({ type: "error", message: startFailure(result.error, command) });
    } else if (result.code !== 0) {
      this.post({ type: "error", message: result.stderr.trim() });
    } else {
      this.lastHtml = this.withBase(result.stdout);
      this.post({ type: "html", html: this.lastHtml });
    }
  }

  /** Lets relative image paths resolve against the recipe's directory. */
  withBase(html) {
    const directory = workingDirectory(this.document);
    if (!directory) {
      return html;
    }
    const base = this.panel.webview.asWebviewUri(vscode.Uri.file(directory));
    return html.replace(/<head>/i, (head) => `${head}<base href="${base}/">`);
  }

  dispose() {
    if (this.disposed) {
      return;
    }
    this.disposed = true;
    clearTimeout(this.timer);
    this.running?.cancel();
    previews.delete(this.document.uri.toString());
    this.panel.dispose();
  }
}

function openPreview(column, preserveFocus) {
  const document = vscode.window.activeTextEditor?.document;
  if (document?.languageId !== "kaboa") {
    vscode.window.showInformationMessage("Open a Kaboa file to preview it.");
    return;
  }
  const existing = previews.get(document.uri.toString());
  if (existing) {
    existing.panel.reveal(column, preserveFocus);
    return;
  }
  previews.set(
    document.uri.toString(),
    new Preview(document, column, preserveFocus),
  );
}

/** Writes `recipe.html` next to `recipe.kb`, like `kaboa compile -f html recipe.kb`. */
async function saveHtml(document) {
  const [command, args] = compileCommand(["-f", "html", document.uri.fsPath]);
  const { result } = run(command, args, { cwd: path.dirname(document.uri.fsPath) });
  const { error, code, stderr } = await result;
  if (error) {
    vscode.window.showErrorMessage(startFailure(error, command));
  } else if (code !== 0) {
    output.appendLine(stderr);
    vscode.window.setStatusBarMessage(
      "Kaboa: the HTML was not written because of an error in the recipe",
      5000,
    );
  } else if (stderr) {
    output.appendLine(stderr);
  }
}

function refreshAll() {
  for (const preview of previews.values()) {
    preview.schedule();
  }
}

function activatePreview(context) {
  output = vscode.window.createOutputChannel("Kaboa Compile");
  // Settings and `kaboa.yaml` change how a recipe is compiled.
  const watcher = vscode.workspace.createFileSystemWatcher("**/kaboa.yaml");
  context.subscriptions.push(
    output,
    watcher,
    watcher.onDidChange(refreshAll),
    watcher.onDidCreate(refreshAll),
    watcher.onDidDelete(refreshAll),
    vscode.commands.registerCommand("kaboa.openPreview", () =>
      openPreview(vscode.ViewColumn.Active, false),
    ),
    vscode.commands.registerCommand("kaboa.openPreviewToSide", () =>
      openPreview(vscode.ViewColumn.Beside, true),
    ),
    vscode.workspace.onDidChangeTextDocument((event) =>
      previews.get(event.document.uri.toString())?.schedule(),
    ),
    vscode.workspace.onDidSaveTextDocument((document) => {
      if (
        document.languageId === "kaboa" &&
        document.uri.scheme === "file" &&
        vscode.workspace.getConfiguration("kaboa").get("compile.onSave")
      ) {
        saveHtml(document);
      }
    }),
    vscode.workspace.onDidChangeConfiguration((event) => {
      if (event.affectsConfiguration("kaboa.compile")) {
        refreshAll();
      }
    }),
    { dispose: () => [...previews.values()].forEach((p) => p.dispose()) },
  );
}

module.exports = { activatePreview };
