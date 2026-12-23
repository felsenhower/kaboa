const cp = require("child_process");

/**
 * Runs a command, with `input` on its stdin.
 *
 * `result` never rejects: it holds `error` if the command could not be started,
 * else the `code` and the decoded `stdout` and `stderr`.
 */
function run(command, args, { cwd, input } = {}) {
  const child = cp.spawn(command, args, {
    cwd,
    // Python would otherwise decode stdin with the locale's encoding.
    env: { ...process.env, PYTHONIOENCODING: "utf-8" },
  });
  const out = [];
  const err = [];
  const result = new Promise((resolve) => {
    child.stdout.on("data", (chunk) => out.push(chunk));
    child.stderr.on("data", (chunk) => err.push(chunk));
    child.on("error", (error) => resolve({ error }));
    child.on("close", (code) =>
      resolve({
        code,
        stdout: Buffer.concat(out).toString("utf8"),
        stderr: Buffer.concat(err).toString("utf8"),
      }),
    );
  });
  // The command may exit before it has read everything.
  child.stdin.on("error", () => {});
  child.stdin.end(input);
  return { result, cancel: () => child.kill() };
}

module.exports = { run };
