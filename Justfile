python := env_var_or_default("PYTHON", "python3")

test-proteus-nim:
    PYTHONPATH=".:${PYTHONPATH:-}" "{{python}}" examples/categorical/nim/proteus_nim.py --verify

play-proteus-nim backend="native-m":
    PYTHONPATH=".:${PYTHONPATH:-}" "{{python}}" examples/categorical/nim/proteus_nim.py --backend "{{backend}}"

test-proteus-nim-solver provider="z3":
    PYTHONPATH=".:${PYTHONPATH:-}" "{{python}}" examples/categorical/nim/proteus_nim.py --verify --provider "{{provider}}"

play-proteus-nim-solver provider="z3" backend="native-m" computer="black":
    PYTHONPATH=".:${PYTHONPATH:-}" "{{python}}" examples/categorical/nim/proteus_nim.py --backend "{{backend}}" --computer "{{computer}}" --provider "{{provider}}"

test-proteus-nim-roots provider="highs":
    PYTHONPATH=".:${PYTHONPATH:-}" "{{python}}" examples/categorical/nim/proteus_nim.py --verify-roots --provider "{{provider}}"
