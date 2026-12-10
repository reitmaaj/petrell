test-proteus-nim:
    PYTHONPATH=".:${PYTHONPATH:-}" python3 examples/categorical/nim/proteus_nim.py --verify

play-proteus-nim backend="native-m":
    PYTHONPATH=".:${PYTHONPATH:-}" python3 examples/categorical/nim/proteus_nim.py --backend "{{backend}}"
