import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { resolve } from 'node:path';

const rootDir = resolve(import.meta.dirname, '..');
const backendDir = resolve(rootDir, 'backend');
const frontendDir = resolve(rootDir, 'frontend');
const pyBin = existsSync(resolve(backendDir, '.venv/bin/python'))
  ? resolve(backendDir, '.venv/bin/python')
  : 'python3';

function runSync(cmd, args, cwd) {
  return new Promise((res, rej) => {
    const p = spawn(cmd, args, { cwd, stdio: 'inherit' });
    p.on('exit', (code) => (code === 0 ? res() : rej(new Error(`${cmd} exited ${code}`))));
  });
}

async function main() {
  console.log('[MediFlow AI] Seeding SQLite & verifying scenarios...');
  await runSync(pyBin, ['seed.py'], backendDir);

  console.log('[MediFlow AI] Starting FastAPI (:8000) and Vite (:5173)...');
  const api = spawn(pyBin, ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000'], {
    cwd: backendDir,
    stdio: 'inherit',
  });
  const ui = spawn('npm', ['run', 'dev'], {
    cwd: frontendDir,
    stdio: 'inherit',
  });

  const shutdown = () => {
    api.kill('SIGTERM');
    ui.kill('SIGTERM');
    process.exit(0);
  };
  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
