"""Select a Google Drive for desktop synced folder once on the user's PC."""
from pathlib import Path


def main():
    print("Google Drive sync setup. Sign in to Drive for desktop on this PC first.")
    try:
        import tkinter as tk
        from tkinter import filedialog
        root=tk.Tk();root.withdraw();root.attributes("-topmost",True)
        selected=filedialog.askdirectory(title="Choose a synced Google Drive folder",mustexist=True)
        root.destroy()
        if not selected:
            print("No change.");return
    except Exception:
        selected=input("Paste an existing Google Drive folder path: ").strip().strip('"')
    folder=Path(selected)
    if not folder.is_absolute() or not folder.is_dir():
        print("Folder not found. Local archives remain enabled.");return
    target=folder/"SPX-tail-reviews";target.mkdir(exist_ok=True)
    config=Path(__file__).resolve().parents[1]/"archives"/"sync-folder.txt"
    config.parent.mkdir(exist_ok=True)
    config.write_text(str(target),encoding="utf-8")
    print("Configured:",target)
    print("Future review ZIPs will be copied here automatically. Check Google Drive for cloud sync.")


if __name__=="__main__":
    main()
