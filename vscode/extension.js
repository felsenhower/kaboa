const vscode = require("vscode");
const { LanguageClient } = require("vscode-languageclient/node");

let client;

function activate() {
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
