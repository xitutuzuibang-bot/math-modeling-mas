"""Two deterministic selection rules on the same small 0-1 allocation tasks."""

import argparse
import csv
from collections import defaultdict
from fractions import Fraction
from itertools import combinations


def exact(items, capacity):
    feasible = (subset for size in range(len(items) + 1)
                for subset in combinations(sorted(items), size)
                if sum(items[item][0] for item in subset) <= capacity)
    return min(feasible, key=lambda subset: (-sum(items[item][1] for item in subset), subset))


def exchange(items, capacity):
    order = sorted(items, key=lambda item: (-Fraction(items[item][1], items[item][0]), item))
    selected = set()
    remaining = capacity
    for item in order:
        weight, reward = items[item]
        if weight <= remaining:
            selected.add(item)
            remaining -= weight

    while True:
        moves = []
        for removed in sorted(selected):
            for added in sorted(items.keys() - selected):
                weight_change = items[added][0] - items[removed][0]
                gain = items[added][1] - items[removed][1]
                if weight_change <= remaining and gain > 0:
                    moves.append((-gain, added, removed, weight_change))
        if not moves:
            return tuple(sorted(selected))
        _, added, removed, weight_change = min(moves)
        selected.remove(removed)
        selected.add(added)
        remaining -= weight_change


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('method', choices=('exact', 'exchange'))
    parser.add_argument('items')
    parser.add_argument('evaluation')
    parser.add_argument('output')
    args = parser.parse_args()
    items = defaultdict(dict)
    with open(args.items, newline='', encoding='utf-8') as stream:
        for row in csv.DictReader(stream):
            items[row['id']][row['item']] = (int(row['weight']), int(row['reward']))
    method = {'exact': exact, 'exchange': exchange}[args.method]
    with open(args.evaluation, newline='', encoding='utf-8') as source, \
            open(args.output, 'w', newline='', encoding='utf-8') as target:
        writer = csv.writer(target)
        writer.writerow(('id', 'selection', 'weight', 'reward', 'unit', 'feasible'))
        for row in csv.DictReader(source):
            group = items[row['id']]
            capacity = int(row['capacity'])
            selected = method(group, capacity)
            weight = sum(group[item][0] for item in selected)
            reward = sum(group[item][1] for item in selected)
            writer.writerow((row['id'], '|'.join(selected), weight, reward, 'reward points',
                             str(weight <= capacity).lower()))
