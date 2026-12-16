"""The desktop print checkpoint. Only a confirmed, current imposed PDF can be sent."""
from pathlib import Path
from tkinter import StringVar, messagebox, simpledialog, ttk

from .. import printout
from ._state import GuiState


class PrintDialog(simpledialog.Dialog):
    def __init__(self, parent, target, paper):
        self.target, self.paper = target, paper
        super().__init__(parent, "Confirm print")

    def body(self, master):
        available = printout.available()
        shell = available["shell"] and not available["sumatrapdf"]
        self.printer = StringVar(self, "")
        self.copies = StringVar(self, "1")
        ttk.Label(master, text=self.target.name, wraplength=410).grid(
            row=0, columnspan=2, sticky="w", pady=8)
        ttk.Label(master, text="Printer").grid(row=1, column=0, sticky="w")
        entry = ttk.Entry(master, textvariable=self.printer, width=35)
        entry.grid(row=1, column=1, sticky="ew")
        ttk.Label(master, text="Blank uses the system default printer").grid(row=2, column=1)
        ttk.Label(master, text="Copies").grid(row=3, column=0, sticky="w")
        copies = ttk.Spinbox(master, from_=1, to=999, width=6, textvariable=self.copies)
        copies.grid(row=3, column=1, sticky="w")
        paper = printout.PAPER_NAMES.get(self.paper.upper(), "A4")
        note = f"Paper {paper}  ·  100% actual size"
        if shell:
            entry.state(["disabled"])
            copies.state(["disabled"])
            note = (f"PDF paper {self.paper}. Windows uses printer defaults for paper, "
                    "copies and scaling. Check actual size in your PDF viewer.")
        ttk.Label(master, text=note, wraplength=410).grid(row=4, columnspan=2, pady=8)
        return entry if not shell else None

    def buttonbox(self):
        ttk.Button(self, text="Print", command=self.ok).pack(side="right", padx=8, pady=8)
        cancel = ttk.Button(self, text="Cancel", command=self.cancel)
        cancel.pack(side="right")
        self.bind("<Escape>", self.cancel)

    def validate(self):
        value = self.copies.get()
        if value.isdecimal() and len(value) <= 3 and 1 <= int(value) <= 999:
            return True
        messagebox.showwarning("Copies", "Enter 1 to 999 copies.", parent=self)
        return False

    def apply(self):
        self.result = self.printer.get().strip() or None, int(self.copies.get())


class PrintingMixin(GuiState):
    def action_print(self):
        self.action_print_preview()

    def action_print_preview(self):
        if self._busy or self.workflow.confirming_print or not self._valid():
            return
        job = self._collect()
        if not self.workflow.current(job):
            if not job.inputs:
                self.var_status.set("nothing to print")
                self.log.write("Nothing to print — add a document first.", "warn")
                return
            if messagebox.askyesno("Rebuild and print?",
                    "The print PDF is missing or out of date. Rebuild and review print settings?",
                    parent=self.winfo_toplevel()):
                self.workflow.print_after = True
                self.action_build()
            return
        flow = self.workflow
        confirmed = flow.finished, flow.output
        result = self.last_results[-1]
        target = Path(result.print_pdf)
        flow.confirming_print = True
        try:
            choice = PrintDialog(self, target, job.sheet.paper).result
        finally:
            flow.confirming_print = False
        if not choice:
            return
        if (self._busy or confirmed != (flow.finished, flow.output)
                or not self._valid() or not flow.current(self._collect())):
            self.var_status.set("Print target changed · review it before printing")
            return
        printer, copies = choice
        try:
            reports = printout.print_job_results(self.job, [result],
                                                 printer=printer, copies=copies)
        except Exception as exc:
            self.var_status.set("print failed")
            self.log.write(f"Printing failed: {exc}", "err")
            return
        for report in reports:
            if report["ok"]:
                name = report.get("printer") or "the system default printer"
                self.var_status.set(f"sent to {name}")
                self.log.write(f"Printed {target.name} to {name} · {report['status']}", "ok")
            else:
                self.var_status.set("print failed")
                self.log.write(report["message"], "err")
