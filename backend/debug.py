import sys

import claim_verify as cv


claim = "Siddaganga Institute of Technology is engineering college"
pages = cv.search_wikipedia(claim)

for page in pages:
    print(page["title"])

pipe = cv._load()
if pipe is None:
    print("MODEL NOT LOADED")
    sys.exit(0)

highest_entailment = 0.0
highest_contradiction = 0.0

for page in pages:
    sentences = cv._sentences(page["text"])
    scores = cv._score(pipe, sentences, claim)
    for sentence, (entailment, contradiction) in zip(sentences, scores):
        highest_entailment = max(highest_entailment, entailment)
        highest_contradiction = max(highest_contradiction, contradiction)
        print(f"ent={entailment:.2f} con={contradiction:.2f}  {sentence[:90]}")

print(f"Highest entailment: {highest_entailment:.2f}")
print(f"Highest contradiction: {highest_contradiction:.2f}")
print(f"SUPPORT_T: {cv.SUPPORT_T}")
print(f"CONTRA_T: {cv.CONTRA_T}")
