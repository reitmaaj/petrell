from pathlib import Path
from petrell import Component, Network, format_state, parallel_policy, parse


def main():
    root = Path(__file__).resolve().parent
    names = ('source', 'relay', 'sink')
    network = Network({name: Component(parse((root / (name + '.pmr')).read_text(encoding='utf-8')),
                                        parallel_policy()) for name in names},
                      {('source', 'relay'), ('relay', 'sink')})
    for _ in range(4):
        network.superstep()
        print(f'Barrier {network.epoch}')
        for name in names:
            print(f'{name}:\n{format_state(network.state(name))}', end='\n')


if __name__ == '__main__':
    main()
