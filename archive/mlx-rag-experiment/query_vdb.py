import argparse
from vdb import VectorDB
from mlx_lm import load, generate
from collections import Counter
import mlx.core as mx

TEMPLATE = """
You are a helpful, respectful and honest assistant. 

Always answer using the context text provided. If a question does not make any sense, or is not factually coherent, explain the problem instead of answering something not correct. If you don't know the answer to a question, please don't share false information. Do not add or create additional questions to the prompt. Only answer a single user question at a time. If the same question is asked multiple times, only answer it once.

Your answers should only address the question once and not include any text after the answer. Do not repeat the answer multiple times. Only include the answer to the question in your response. Do not include any pre-text or post-text. Please be concise with your answer.

Example Query: "What is Ally?". 
Good Example Response: "Ally is an external tool integrated with Canvas to automatically provide instructors with an analysis and accessibility score for most course materials, deliver guidance to instructors on how to improve the accessibility of course content, and provide students with accessible, alternative formats for many course materials."
This answers the question directly and concisely without any additional information, even though the token count is less than the maximum allowed. 

CONTEXT (A passage from a doument. Use this to answer the question, if relevant. This is not part of the user query): {context}

QUESTION (This is the user query): {question}
"""

# WORK ON PROMPT
# WORK ON CHUNKING, USING SYNONYMS ON KEYWORDS

if __name__ == "__main__":
    print("Script started")
    parser = argparse.ArgumentParser(description="Query a vector DB")
    # Input
    parser.add_argument(
        "--question",
        type=str,
        help="The question that needs to be answered",
    )
    # Input
    parser.add_argument(
        "--vdb",
        type=str,
        default="vdb.npz",
        help="The path to read the vector DB",
    )

    args = parser.parse_args()

    print("1a. Question argument:", args.question)
    print("1b. Vector DB path:", args.vdb)

    m = VectorDB(args.vdb)
    print("2. VectorDB object:", m)

    context = m.query(args.question)
    print("3. Query result context:", context) # KEY

    prompt = TEMPLATE.format(context=context, question=args.question)
    print("4. Prompt:", prompt) # KEY
    
    model, tokenizer = load("mlx-community/Meta-Llama-3-8B-Instruct") 
    # mlx-community/Meta-Llama-3-8B-Instruct
    # mlx-community/NeuralBeagle14-7B-4bit-mlx
    generate(model, tokenizer, prompt=prompt, verbose=True, max_tokens=100)