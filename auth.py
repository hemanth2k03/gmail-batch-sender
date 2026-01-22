import os
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/gmail.send"]

def main():
    if not os.path.exists("credentials.json"):
        raise FileNotFoundError("Missing credentials.json in this folder.")

    flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
    creds = flow.run_local_server(port=0)

    with open("token.json", "w", encoding="utf-8") as f:
        f.write(creds.to_json())

    print("✅ token.json created. Keep it private.")

if __name__ == "__main__":
    main()
