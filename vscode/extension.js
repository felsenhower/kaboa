const vscode = require("vscode");
const { LanguageClient } = require("vscode-languageclient/node");
const { activatePreview } = require("./preview");

let client;

function activate(context) {
  activatePreview(context);

  const [command, ...args] = vscode.workspace
    .getConfiguration("kaboa")
    .get("server.command");
  client = new LanguageClient(
    "kaboa",
    "Kaboa",
    { command, args },
    { documentSelector: [{ language: "kaboa" }] },
  );
  client.start();
}

function deactivate() {
  return client?.stop();
}

module.exports = { activate, deactivate };
