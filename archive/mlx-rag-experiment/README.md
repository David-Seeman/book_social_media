Testing MLX-LM for RAG

## Getting started

Modified from: https://github.com/vegaluisjose/mlx-rag

* Install requirements
```bash
python3 -m pip install -r requirements.txt
```

* Create vector database from a pdf file
```bash
python3 create_vdb.py --pdf ally.pdf --vdb vdb.npz
```

* Query database (pdf file)
```bash
python3 query_vdb.py --question "How do I set up Ally?"
```
