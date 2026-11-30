"""Modal dialog window with tabs for tuning categories and custom tuning creation."""
import tkinter as tk
from tkinter import messagebox, ttk

from ..app import TunerState
from ..music import Tuning, TuningId
from . import theme


class TuningDialog(tk.Toplevel):
    def __init__(self, parent: tk.Tk, state: TunerState):
        super().__init__(parent)
        self.state = state
        self.title("Select Guitar Tuning")
        self.geometry("640x520")
        self.minsize(560, 440)
        self.transient(parent)
        self.grab_set()

        main = ttk.Frame(self, padding=12)
        main.pack(fill="both", expand=True)
        ttk.Label(main, text="Choose a target tuning or create a custom one:",
                  font=(theme.FONT_FAMILY, 11, "bold")).pack(anchor="w", pady=(0, 8))

        notebook = ttk.Notebook(main)
        notebook.pack(fill="both", expand=True)

        for cat_name, tunings in state.library.categories().items():
            tab = ttk.Frame(notebook, padding=10)
            notebook.add(tab, text=f" {cat_name} ")
            self._build_category_tab(tab, cat_name, tunings)

        custom_tab = ttk.Frame(notebook, padding=10)
        notebook.add(custom_tab, text=" Custom Tuning ")
        self._build_custom_tab(custom_tab)

        btn_bar = ttk.Frame(main, padding=(0, 10, 0, 0))
        btn_bar.pack(fill="x")
        ttk.Button(btn_bar, text="Close", command=self.destroy).pack(side="right", padx=4)

        active_cat = state.tuning.category
        for idx, tab_id in enumerate(notebook.tabs()):
            if notebook.tab(tab_id, "text").strip() == active_cat:
                notebook.select(idx)
                break
        self.focus_set()

    def _build_category_tab(self, parent: ttk.Frame, cat_name: str, tunings: dict) -> None:
        paned = ttk.PanedWindow(parent, orient="horizontal")
        paned.pack(fill="both", expand=True)

        list_frame = ttk.Frame(paned)
        paned.add(list_frame, weight=1)
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical")
        listbox = tk.Listbox(list_frame, yscrollcommand=scrollbar.set, font=(theme.FONT_FAMILY, 10),
                             activestyle="none", selectmode="single")
        scrollbar.config(command=listbox.yview)
        scrollbar.pack(side="right", fill="y")
        listbox.pack(side="left", fill="both", expand=True)

        names = list(tunings.keys())
        for idx, name in enumerate(names):
            listbox.insert("end", f"  {name}")
            if TuningId(cat_name, name) == self.state.tuning.id:
                listbox.selection_set(idx)
                listbox.see(idx)

        detail = ttk.Frame(paned, padding=(12, 4))
        paned.add(detail, weight=1)
        title_lbl = ttk.Label(detail, font=(theme.FONT_FAMILY, 11, "bold"))
        title_lbl.pack(anchor="w", pady=(0, 6))
        formula_lbl = ttk.Label(detail, foreground=theme.MUTED)
        formula_lbl.pack(anchor="w", pady=(0, 8))

        box = ttk.LabelFrame(detail, text="Inferred Strings & Frequencies", padding=8)
        box.pack(fill="both", expand=True, pady=(0, 10))
        strings_lbl = ttk.Label(box, justify="left", font=(theme.FONT_FAMILY, 10))
        strings_lbl.pack(anchor="nw", fill="both", expand=True)

        apply_btn = ttk.Button(detail, text="\u2713 Apply & Select Tuning", state="disabled")
        apply_btn.pack(fill="x", pady=4)

        def on_select(_event=None):
            sel = listbox.curselection()
            if not sel:
                title_lbl.config(text="")
                formula_lbl.config(text="")
                strings_lbl.config(text="")
                apply_btn.config(state="disabled")
                return
            name = names[sel[0]]
            formula = tunings[name]
            title_lbl.config(text=name)
            formula_lbl.config(text=f"Formula: {formula}")
            try:
                strings = Tuning.from_formula(name, cat_name, formula).strings(self.state.a4_hz)
                strings_lbl.config(text="\n".join(f"\u2022 {s.label}: {s.frequency_hz:.2f} Hz" for s in strings))
                apply_btn.config(state="normal",
                                 command=lambda: (self.state.select_tuning(TuningId(cat_name, name)), self.destroy()))
            except Exception as e:
                strings_lbl.config(text=f"Error parsing notes: {e}")
                apply_btn.config(state="disabled")

        listbox.bind("<<ListboxSelect>>", on_select)
        listbox.bind("<Double-Button-1>", lambda _e: apply_btn.invoke() if str(apply_btn["state"]) == "normal" else None)
        if names:
            on_select()

    def _build_custom_tab(self, parent: ttk.Frame) -> None:
        container = ttk.Frame(parent, padding=8)
        container.pack(fill="both", expand=True)
        form = ttk.Frame(container)
        form.pack(fill="x", pady=(0, 12))

        ttk.Label(form, text="Tuning Name:").grid(row=0, column=0, sticky="w", pady=4)
        name_var = tk.StringVar(value="Custom Tuning")
        ttk.Entry(form, textvariable=name_var, width=32).grid(row=0, column=1, sticky="w", padx=8, pady=4)

        ttk.Label(form, text="Category:").grid(row=1, column=0, sticky="w", pady=4)
        cats = list(self.state.library.categories().keys())
        cat_var = tk.StringVar(value=cats[0] if cats else "6-String")
        ttk.Combobox(form, textvariable=cat_var,
                     values=cats + (["Custom"] if "Custom" not in cats else []), width=30
                     ).grid(row=1, column=1, sticky="w", padx=8, pady=4)

        ttk.Label(form, text="Notes:").grid(row=2, column=0, sticky="w", pady=4)
        notes_var = tk.StringVar(value="D A D G B E")
        ttk.Entry(form, textvariable=notes_var, width=32).grid(row=2, column=1, sticky="w", padx=8, pady=4)

        ttk.Label(
            form,
            text="Space-separated notes from low to high string.\n"
                 "Octave is optional (e.g. 'C G C F A D' or 'C2 G2 C3 F3 A3 D4').",
            foreground=theme.MUTED, font=(theme.FONT_FAMILY, 9),
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(2, 8))

        preview_box = ttk.LabelFrame(container, text="Live Inferred Strings Preview", padding=10)
        preview_box.pack(fill="both", expand=True, pady=(0, 12))
        preview_lbl = ttk.Label(preview_box, font=(theme.FONT_FAMILY, 10), justify="left")
        preview_lbl.pack(anchor="nw", fill="both", expand=True)

        status_lbl = ttk.Label(container, foreground=theme.HINT_BAD)
        status_lbl.pack(anchor="w", pady=(0, 4))

        def refresh_preview(*_args):
            text = notes_var.get().strip()
            if not text:
                preview_lbl.config(text="(Enter note names above)")
                status_lbl.config(text="")
                return
            try:
                strings = Tuning.from_formula("preview", "", text).strings(self.state.a4_hz)
                chips = "   ".join(f"{s.label} ({s.frequency_hz:.1f} Hz)" for s in strings)
                preview_lbl.config(text=f"Total Strings: {len(strings)}\n\n{chips}")
                status_lbl.config(text="")
            except ValueError as e:
                preview_lbl.config(text="")
                status_lbl.config(text=f"Invalid format: {e}")

        notes_var.trace_add("write", refresh_preview)
        refresh_preview()

        def save_and_apply():
            try:
                self.state.add_custom_tuning(cat_var.get(), name_var.get(), notes_var.get())
            except ValueError as e:
                messagebox.showerror("Invalid tuning", str(e), parent=self)
                return
            self.destroy()

        ttk.Button(container, text="\u2713 Save & Apply Tuning", command=save_and_apply).pack(fill="x")
