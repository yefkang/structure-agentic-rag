import subprocess
import os
import time
import signal
import sys


ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

def run():
    # ---------------------------------------------------------
    # 1.  Backend (Python)
    # ---------------------------------------------------------
    backend_dir = os.path.join(ROOT_DIR, "backend")

    print("🚀 Starting Backend...")
    backend_process = subprocess.Popen(
        ["python", "app.py"], 
        cwd=backend_dir,
        shell=False 
    )
    print(f"🐍 Backend started (PID: {backend_process.pid})")

    # ---------------------------------------------------------
    # 2. Frontend (Next.js)
    # ---------------------------------------------------------
    frontend_dir = os.path.join(ROOT_DIR, "frontend")

    print("🚀 Starting Frontend...")
    frontend_process = subprocess.Popen(
        "npm run dev", 
        cwd=frontend_dir, 
        shell=True,
        preexec_fn=os.setsid 
    )
    print(f"⚛️ Frontend started (PGID: {os.getpgid(frontend_process.pid)})")


    try:
        while True:
            time.sleep(1)
            if backend_process.poll() is not None:
                print("⚠️ Backend exited unexpectedly.")
                break
            if frontend_process.poll() is not None:
                print("⚠️ Frontend exited unexpectedly.")
                break
    except KeyboardInterrupt:
        print("\n🛑 Stopping services...")
    finally:
        backend_process.terminate()
        
        try:
            os.killpg(os.getpgid(frontend_process.pid), signal.SIGTERM)
        except Exception:
            pass
            
        print("✅ Stopped.")

if __name__ == "__main__":
    run()