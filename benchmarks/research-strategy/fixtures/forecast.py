"""Fixed one-step forecast rules over a time-stamped synthetic fixture."""

import argparse
import csv
from collections import defaultdict
from datetime import datetime
from pathlib import Path


def rows(path):
    with open(path, newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def stamp(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00'))


def forecasts(features, evaluation, method):
    for row in evaluation:
        available = {f['feature']: int(f['value']) for f in features[row['id']]
                     if stamp(f['available_at']) <= stamp(row['prediction_at'])}
        if method == 'leaky-control':
            # Deliberate negative control. Read a row whose timestamp is too late.
            prediction = next(int(f['value']) for f in features[row['id']] if f['feature'] == 'late')
        else:
            prediction = available[method]
        yield {'id': row['id'], 'prediction': prediction, 'flag': int(prediction >= 10),
               'eligible_lag1': available['lag1'], 'eligible_lag3': available['lag3'],
               'absolute_error': abs(prediction - int(row['actual'])), 'unit': 'signal units',
               'window': 'six fixed one-step origins', 'feasible': 'true'}


def write(path, rows):
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('method', choices=('lag1', 'lag3', 'leaky-control', 'batch'))
    parser.add_argument('features')
    parser.add_argument('evaluation')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    features = defaultdict(list)
    for feature in rows(args.features):
        features[feature['id']].append(feature)
    evaluation = rows(args.evaluation)
    if args.method == 'batch':
        write(args.output.with_suffix('.lag1.csv'), list(forecasts(features, evaluation, 'lag1')))
    method = 'lag3' if args.method == 'batch' else args.method
    write(args.output, list(forecasts(features, evaluation, method)))
