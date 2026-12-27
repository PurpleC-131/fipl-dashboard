"""Prints today's audit anchor and appends it to anchors.txt.

Copy the line somewhere OUTSIDE this computer: WhatsApp it to yourself, email it, or print it.
Run daily, for example at shift change.   Run:  python -m scripts.audit_anchor
"""
from sqlmodel import Session

from app.db import engine
from app.services.audit import make_anchor


def main():
    with Session(engine) as session:
        line = make_anchor(session)
    with open("anchors.txt", "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line)
    print("Saved to anchors.txt. Now copy it outside this computer.")


if __name__ == "__main__":
    main()
