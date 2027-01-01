// Starts the built program, as a visitor would reach it. "check" builds it first.
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export async function start() {
  const program = fileURLToPath(new URL('../.build/dinner-clock', import.meta.url));
  const child = spawn(program, { env: { ...process.env, PORT: '0' }, stdio: ['ignore', 'pipe', 'inherit'] });
  const address = await new Promise((resolve, reject) => {
    child.on('error', reject);
    child.on('exit', (code) => reject(new Error(`the program ended with ${code}`)));
    child.stdout.once('data', (line) => resolve(/port (\d+)/.exec(line)[1]));
  });
  return { url: `http://127.0.0.1:${address}`, stop: () => child.kill() };
}
