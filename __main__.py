"""CLI entry point: python -m medical_reasoning [api|dashboard]"""

import sys


def main():
    if len(sys.argv) < 2:
        print("Usage: python -m medical_reasoning <command> [port]")
        print("")
        print("Commands:")
        print("  api        Start the FastAPI REST API (default port 8000)")
        print("  dashboard  Start the Streamlit dashboard (default port 8501)")
        sys.exit(1)

    command = sys.argv[1]

    if command == "api":
        from dotenv import load_dotenv
        load_dotenv()

        import uvicorn
        from web.api.app import app

        port = int(sys.argv[2]) if len(sys.argv) > 2 else 8000
        print(f"Starting API server on http://0.0.0.0:{port}")
        print(f"Docs at http://localhost:{port}/docs")
        uvicorn.run(app, host="0.0.0.0", port=port)

    elif command == "dashboard":
        import subprocess

        port = sys.argv[2] if len(sys.argv) > 2 else "8501"
        print(f"Starting Streamlit dashboard on http://localhost:{port}")
        subprocess.run([
            sys.executable, "-m", "streamlit", "run",
            "web/dashboard/app.py",
            "--server.port", port,
            "--server.headless", "true",
        ])

    else:
        print(f"Unknown command: {command}")
        print("Use 'api' or 'dashboard'")
        sys.exit(1)


if __name__ == "__main__":
    main()
