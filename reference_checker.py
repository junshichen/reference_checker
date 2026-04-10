import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import pandas as pd
import threading
import re
import requests
import fitz  # PyMuPDF
from habanero import Crossref
from rapidfuzz import fuzz
import arxiv

class FinalUniversalGuardV10:
    def __init__(self, root):
        self.root = root
        self.root.title("Reference Integrity Guard v10.0")
        self.root.geometry("800x550")
        
        self.cr = Crossref()
        self.arxiv_client = arxiv.Client()
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': 'Mozilla/5.0'})

        # UI Layout
        tk.Label(root, text="Academic Reference Auditor", font=("Arial", 16, "bold")).pack(pady=15)
        self.btn = tk.Button(root, text="Upload PDF for Audit", command=self.start, 
                            bg="#1a5276", fg="white", font=("Arial", 10, "bold"), padx=30, pady=10)
        self.btn.pack(pady=10)
        
        self.progress = ttk.Progressbar(root, length=600, mode='determinate')
        self.progress.pack(pady=20)
        
        self.status = tk.Label(root, text="Ready", font=("Consolas", 9))
        self.status.pack()

    def clean_text(self, text):
        """Removes PDF encoding artifacts and fixes line-break hyphens."""
        text = text.encode('ascii', 'ignore').decode('ascii')
        text = re.sub(r'(\w+)-\s+(\w+)', r'\1\2', text) # Fix po- sitioning
        return " ".join(text.split())

    def extract_clean_title(self, text):
        """Tries to find the title by stripping author blocks."""
        # IEEE: Title is often in quotes
        quoted = re.findall(r'\"(.*?)\"', text)
        if quoted: return quoted[0]

        # Fallback: remove author initials (e.g., A. B. Name,)
        # and take the next big chunk of text
        temp = re.sub(r'([A-Z]\.\s*)+[\w\s-]+,', '', text)
        return temp.strip()[:120]

    def verify_entry(self, raw_ref):
        cleaned = self.clean_text(raw_ref)
        
        # 1. URL Check (OxTS / arXiv)
        urls = re.findall(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', raw_ref)
        if urls:
            url = urls[0].rstrip('.,')
            try:
                r = self.session.head(url, timeout=5, allow_redirects=True)
                if r.status_code < 400:
                    return f"VALID LINK ({r.status_code})", r.url, "100%"
            except: pass

        # 2. API Search
        title_query = self.extract_clean_title(cleaned)
        # Deep clean query for API (remove years/vol/pp)
        search_query = re.sub(r'(Vol\.|pp\.|no\.|Proc\.|IEEE|20\d{2})', '', title_query)

        try:
            # Crossref Search
            res = self.cr.works(query=search_query, limit=3)
            if res['message']['items']:
                for item in res['message']['items']:
                    found_title = item.get('title', [""])[0]
                    score = fuzz.partial_ratio(search_query.lower(), found_title.lower())
                    if score > 75:
                        return "VALID", found_title, f"{int(score)}%"

            # arXiv Search
            search = arxiv.Search(query=search_query, max_results=1)
            result = next(self.arxiv_client.results(search), None)
            if result:
                score = fuzz.partial_ratio(search_query.lower(), result.title.lower())
                if score > 75:
                    return "VALID (arXiv)", result.title, f"{int(score)}%"
        except: pass

        # 3. Thesis / Book Fallback
        if any(k in cleaned.lower() for k in ["thesis", "dissertation", "book", "academic press", "university"]):
            return "CHECK MANUALLY (Book/Thesis)", "Indicators found in text", "N/A"

        return "SUSPICIOUS / NOT FOUND", "N/A", "0%"

    def run_audit(self, path):
        try:
            doc = fitz.open(path)
            full_text = "".join([p.get_text("text") for p in doc])
            parts = re.split(r'\n\s*(?:References|Bibliography)\s*\n', full_text, flags=re.IGNORECASE)
            
            if len(parts) < 2:
                messagebox.showerror("Error", "References section not found.")
                return

            # Split by [1]
            refs = [r for r in re.split(r'\[\d+\]', parts[-1]) if len(r.strip()) > 25]
            self.progress["maximum"] = len(refs)
            
            report = []
            for i, r in enumerate(refs):
                self.status.config(text=f"Checking {i+1}/{len(refs)}...")
                status, match, score = self.verify_entry(r)
                report.append({
                    "ID": i+1,
                    "Status": status,
                    "Confidence": score,
                    "Match": match,
                    "Original Text": self.clean_text(r)[:100]
                })
                self.progress["value"] = i + 1
                self.root.update_idletasks()

            df = pd.DataFrame(report)
            save_path = filedialog.asksaveasfilename(defaultextension=".csv")
            if save_path:
                df.to_csv(save_path, index=False)
                messagebox.showinfo("Success", "Report Generated.")
        finally:
            self.btn.config(state="normal")
            self.status.config(text="Ready")
            self.progress["value"] = 0

    def start(self):
        path = filedialog.askopenfilename(filetypes=[("PDF", "*.pdf")])
        if path:
            self.btn.config(state="disabled")
            threading.Thread(target=self.run_audit, args=(path,), daemon=True).start()

if __name__ == "__main__":
    root = tk.Tk()
    app = FinalUniversalGuardV10(root)
    root.mainloop()