import mlx.core as mx
from model import Model
from typing import List, Optional
from unstructured.partition.pdf import partition_pdf
import math


def split_text_into_chunks(text, chunk_size, overlap):
    """
    Split text into chunks with a specified size and overlap.

    Parameters:
    - text (str): The input text to be split into chunks.
    - chunk_size (int): The size of each chunk.
    - overlap (int): The number of characters to overlap between consecutive chunks.

    Returns:
    - List of chunks (str).
    """
    if chunk_size <= 0 or overlap < 0:
        raise ValueError("Invalid chunk size or overlap value.")

    chunks = []
    start = 0

    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]
        chunks.append(chunk)
        start += chunk_size - overlap

    return chunks


# takes as an input a list of strings
# the first output element is the data as a flatten array
# the second output element is the length of each string in the list
def chunks_to_mx_array(chunks: List[str]) -> (mx.array, mx.array):
    data = [ord(char) for string in chunks for char in string]
    lengths = [len(string) for string in chunks]
    return (mx.array(data), mx.array(lengths))


# This is doing the reverse operation of chunks_to_mx_array
def mx_array_to_chunks(data: mx.array, lengths: mx.array) -> List[str]:
    i = 0
    output = []
    for l in lengths:
        j = l.item() + i
        x = [chr(d.item()) for d in data[i:j]]
        output.append("".join(x))
        i = l.item()
    return output


class VectorDB:
    def __init__(self, vdb_file: Optional[str] = None) -> None:
        self.model = Model()
        self.embeddings = None
        self.content = None
        if vdb_file:
            try:
                vdb = mx.load(vdb_file)
                self.embeddings = vdb["embeddings"]
                chunk_data = vdb["chunk_data"]
                chunk_lengths = vdb["chunk_lengths"]
                self.content = mx_array_to_chunks(chunk_data, chunk_lengths)
            except Exception as e:
                raise Exception(f"failed with {e}")

    def ingest(self, content: str) -> None:
        chunks = split_text_into_chunks(text=content, chunk_size=250, overlap=0)
        self.embeddings = self.model.run(chunks)
        self.content = chunks

    def query(self, text: str) -> str: # NOT GETTING GOOD CHUNKS
        query_emb = self.model.run(text)
        query_norm = query_emb / mx.linalg.norm(query_emb)

        doc_norms = self.embeddings / mx.linalg.norm(self.embeddings, axis=1, keepdims=True)
        scores = mx.matmul(query_norm, doc_norms.T) * 100

        # Convert scores to a Python list and compute the top-k indices in pure Python.
        # This handles both shapes like [n] and [[n]] (batch dim).
        scores_list = scores.tolist()
        # unwrap batch dimension if present
        if len(scores_list) > 0 and isinstance(scores_list[0], (list, tuple)):
            row = scores_list[0]
        else:
            row = scores_list

        k = 2
        # get indices of top k scores (descending)
        topk_indices = sorted(range(len(row)), key=lambda i: row[i], reverse=True)[:k]
        responses = [self.content[i] for i in topk_indices]
        return responses

        # fallback (unused): embed and pick argmax
        query_emb = self.model.run(text) # Embed query
        scores = mx.matmul(query_emb, self.embeddings.T) * 100
        response = self.content[mx.argmax(scores).item()]
        return response

    def savez(self, vdb_file) -> None:
        chunk_data, chunk_lengths = chunks_to_mx_array(self.content)
        mx.savez(
            vdb_file,
            embeddings=self.embeddings,
            chunk_data=chunk_data,
            chunk_lengths=chunk_lengths,
        )


def vdb_from_pdf(pdf_file: str) -> VectorDB:
    model = VectorDB()
    elements = partition_pdf(pdf_file)
    content = "\n\n".join([e.text for e in elements])
    model.ingest(content=content)
    return model
