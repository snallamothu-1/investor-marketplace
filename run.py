"""Start the app locally:  python run.py  then open http://127.0.0.1:5001

Port 5001 is used because on macOS port 5000 is taken by AirPlay Receiver.
Choose another port with:  PORT=8000 python run.py
"""

import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 5001)))
