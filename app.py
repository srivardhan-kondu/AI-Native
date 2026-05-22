import os
import sys
import subprocess
import time
from dotenv import load_dotenv

def main():
    print("========================================")
    print("  Starting CodeGen Pipeline System")
    print("========================================")
    
    # Load environment variables
    load_dotenv()
    
    # Check for .venv
    python_cmd = sys.executable
    if os.path.exists(".venv/bin/python"):
        python_cmd = ".venv/bin/python"
        streamlit_cmd = ".venv/bin/streamlit"
    else:
        streamlit_cmd = "streamlit"

    processes = []
    
    try:
        print(">>> Starting Jira Polling Server...")
        # Copy env and inject any vars if needed
        env = os.environ.copy()
        
        polling_proc = subprocess.Popen(
            [python_cmd, "polling-server.py"],
            env=env,
            stdout=sys.stdout,
            stderr=sys.stderr
        )
        processes.append(polling_proc)
        
        # Give the server a second to start
        time.sleep(2)
        
        print("\n>>> Starting Client Dashboard (Streamlit on port 8502)...")
        dashboard_proc = subprocess.Popen(
            [streamlit_cmd, "run", "dashboard/app.py", "--server.port=8502", "--server.headless=true"],
            stdout=sys.stdout,
            stderr=sys.stderr
        )
        processes.append(dashboard_proc)
        
        print("\n========================================")
        print("✅ System is LIVE!")
        print("📡 Polling Server: Checking Jira every 15s")
        print("📊 Dashboard URL: http://localhost:8502")
        print("Press Ctrl+C to stop both servers.")
        print("========================================\n")
        
        # Wait for both processes to keep script running
        for p in processes:
            p.wait()
            
    except KeyboardInterrupt:
        print("\n\n>>> Shutting down system...")
        for p in processes:
            p.terminate()
        for p in processes:
            p.wait()
        print(">>> Goodbye!")

if __name__ == "__main__":
    main()
