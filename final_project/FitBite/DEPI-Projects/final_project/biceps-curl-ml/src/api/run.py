import argparse

import uvicorn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    uvicorn.run("src.api.app:create_app", factory=True, host=a.host, port=a.port)


if __name__ == "__main__":
    main()
