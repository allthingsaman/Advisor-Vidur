
# The AI's pause after a busy reply (vidur/ai.py) is real seconds: no test waits for it.
from vidur import ai as _ai

_ai.pause = lambda seconds: None
