"""Step 2: write the long-form script for the newest chosen topic."""
from s1_topic import ROOT, ask_llm, read, latest_video

DEFAULT_PROMPT = """Write a narrated story script of 1200 to 1500 words for an 8 to 10 minute YouTube video.
Open on the strangest moment, raise a new question before answering the last one, and add a twist
every 2 minutes. Use few characters and places, simple spoken English, and an ending that pays off.
Return only the words the narrator says: no headings, stage directions or markdown."""

def main():
    folder = latest_video("topic.md")
    if not folder:
        return print("No topic found. Run step 1 first.")
    out = folder / "script.md"
    if out.exists() and out.stat().st_size:
        if input("A script already exists. Write a new one? (y/n) ").strip().lower() != "y":
            return

    base = "\n\n".join([
        read("prompts/script_prompt.md") or DEFAULT_PROMPT,
        "Lessons from earlier work:\n" + read("memory/lessons.md"),
        "Topic:\n" + (folder / "topic.md").read_text(encoding="utf-8-sig")])
    prompt, script = base, ""
    while True:
        print("\nWriting, this can take a few minutes...")
        try:
            script = ask_llm(prompt).strip()
        except (ValueError, OSError) as e:
            print("Request failed:", e)
            if input("Try again? (y/n) ").strip().lower() == "y":
                continue
            return
        draft = folder / "script_draft.md"
        draft.write_text(script, encoding="utf-8")
        print("\n" + script)
        print(f"\nWords: {len(script.split())}  (also saved in {draft})")
        choice = input("\nType y to approve, q to quit, or say what to change: ").strip()
        if choice.lower() == "q":
            return
        if choice.lower() == "y":
            out.write_text(script, encoding="utf-8")
            return print("Saved:", out)
        if choice:
            prompt = f"{base}\n\nCurrent script:\n{script}\n\nRewrite the whole script with this change: {choice}"

if __name__ == "__main__":
    main()