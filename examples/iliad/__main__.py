import argparse
from .scenario import CAST, GODS, run
def main():
    p = argparse.ArgumentParser(description="Homeric PMR scenario, experimental")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--turns", type=int, default=150)
    p.add_argument("--human", choices=(*CAST, *GODS, "none"), default="none")
    a = p.parse_args()
    state, history = run(a.seed, a.turns, None if a.human == "none" else a.human)
    for i, (actor, deed, target) in enumerate(history, 1):
        print(f"{i:3}. {actor}: {deed} {target}")
    print("Burial closure:", any(x.name == "closure" for x in state))
if __name__ == "__main__":
    main()
