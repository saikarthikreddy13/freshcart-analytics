"""Execute notebooks/analysis.ipynb top to bottom and save the outputs in place.

Run:  .venv\\Scripts\\python notebooks\\run_notebook.py

Why not `jupyter nbconvert --execute`? On this Windows laptop Smart App Control
blocks a DLL that nbconvert imports (turbohtml). nbclient is the engine
nbconvert uses underneath, so calling it directly runs the notebook identically.
"""
from pathlib import Path

import nbformat
from nbclient import NotebookClient

path = Path(__file__).with_name("analysis.ipynb")
nb = nbformat.read(path, as_version=4)
NotebookClient(nb, timeout=1800, kernel_name="python3",
               resources={"metadata": {"path": str(path.parent)}}).execute()
nbformat.write(nb, path)
errors = [o for c in nb.cells if c.cell_type == "code" for o in c.get("outputs", []) if o.get("output_type") == "error"]
print(f"Executed {path.name}: {sum(c.cell_type == 'code' for c in nb.cells)} code cells, {len(errors)} errors")
