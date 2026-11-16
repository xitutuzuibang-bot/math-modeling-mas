"""Recompute published comparison outputs and displays from validated receipts."""
from decimal import Decimal
import math
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

if __package__:
    from .experiment_runner import _path, _rows, aggregate_metric
    from .research_protocol import protocol_digest
else:
    from experiment_runner import _path, _rows, aggregate_metric
    from research_protocol import protocol_digest


def lineage_digest(row):
    """Freeze the derivation choices, units and conditions in the study review."""
    return protocol_digest({
        'outputs': row['output_lineage'],
        'values': {name: {key: value.get(key) for key in ('lineage', 'unit', 'condition')}
                   for name, value in row.get('values', {}).items()},
    })


def _finite(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('finite numeric derivation parameter required')
    return value


def _display(value, decimals):
    if type(decimals) is not int or not 0 <= decimals <= 15:
        raise ValueError('lineage decimals must be an integer from 0 to 15')
    return f'{_finite(value):.{decimals}f}'


def _scalar(root, source, receipts):
    receipt = receipts[source['receipt_id']]
    fields = set(source)
    if fields == {'receipt_id', 'metric'}:
        return _finite(receipt['metrics'][source['metric']])
    if fields == {'receipt_id', 'column', 'aggregation'}:
        return aggregate_metric(root, receipt['outputs'][0]['path'], source['column'], source['aggregation'])
    raise ValueError('unsupported scalar source in result lineage')


def _expected_value(root, expression, receipts):
    decimals = expression['decimals']
    source = {key: value for key, value in expression.items() if key != 'decimals'}
    if set(source) == {'terms', 'offset'}:
        terms = source['terms']
        if not isinstance(terms, list) or not terms:
            raise ValueError('linear combination requires source terms')
        values = []
        for term in terms:
            coefficient = _finite(term['coefficient'])
            if set(term) != {'coefficient', 'source'} or coefficient == 0:
                raise ValueError('linear combination terms require a nonzero coefficient and source')
            values.append(coefficient * _scalar(root, term['source'], receipts))
        return _display(math.fsum(values) + _finite(source['offset']), decimals)
    return _display(_scalar(root, source, receipts), decimals)


def _project_field(spec, row, ordinal):
    if isinstance(spec, str):
        return row[spec]
    if spec == {'ordinal': True}:
        return str(ordinal)
    if isinstance(spec, dict) and set(spec) == {'source', 'scale', 'offset', 'decimals'}:
        scale = _finite(spec['scale'])
        if scale == 0:
            raise ValueError('projected conversions require a nonzero scale')
        value = _finite(float(row[spec['source']])) * scale + _finite(spec['offset'])
        return _display(value, spec['decimals'])
    raise ValueError('unsupported CSV projection field in result lineage')


def _projected_rows(root, spec, receipts):
    source = receipts[spec['receipt_id']]['outputs'][0]['path']
    columns = spec['columns']
    if not isinstance(columns, dict) or not columns or not any(v != {'ordinal': True} for v in columns.values()):
        raise ValueError('projection needs at least one executed source column')
    for ordinal, row in enumerate(_rows(root, source), 1):
        yield {name: _project_field(field, row, ordinal) for name, field in columns.items()}


def _check_workbook(root, path, sheets, receipts):
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    try:
        workbook = load_workbook(_path(root, path), read_only=True, data_only=False)
    except (BadZipFile, InvalidFileException, ParseError) as exc:
        raise ValueError(f'{path}: invalid workbook projection') from exc
    try:
        if not isinstance(sheets, dict) or not sheets or set(workbook.sheetnames) != set(sheets):
            raise ValueError(f'{path}: workbook projection must cover every worksheet')
        for sheet, spec in sheets.items():
            if set(spec) != {'receipt_id', 'columns'}:
                raise ValueError(f'{path}/{sheet}: invalid workbook projection')
            rows = workbook[sheet].iter_rows()
            names = [cell.value for cell in next(rows, ())]
            if len(names) != len(spec['columns']) or set(names) != set(spec['columns']):
                raise ValueError(f'{path}/{sheet}: workbook projection header mismatch')
            for ordinal, (wanted, cells) in enumerate(zip(_projected_rows(root, spec, receipts), rows, strict=True), 2):
                for name, cell in zip(names, cells, strict=True):
                    value = cell.value
                    if isinstance(spec['columns'][name], str):
                        matches = value == wanted[name]
                    else:
                        matches = type(value) in (int, float) and Decimal(str(value)) == Decimal(wanted[name])
                    if cell.data_type == 'f' or not matches:
                        raise ValueError(f'{path}/{sheet}: workbook projection differs at row {ordinal}, column {name}')
    except (BadZipFile, ParseError) as exc:
        raise ValueError(f'{path}: invalid workbook projection') from exc
    finally:
        workbook.close()


def check_result_lineage(root, row, receipts):
    """Validate exact artifact coverage and every displayed value for one result."""
    outputs = {item['path']: item for item in row['outputs']}
    contract = row.get('output_lineage')
    if (not isinstance(contract, dict) or set(contract) != set(outputs)
            or len(outputs) != len(row['outputs'])):
        raise ValueError('output lineage must cover every distinct declared output')
    for path, spec in contract.items():
        if spec['kind'] == 'receipt' and set(spec) == {'kind', 'receipt_id'}:
            receipt_output = receipts[spec['receipt_id']]['outputs'][0]
            if outputs[path] != receipt_output:
                raise ValueError(f'{path}: direct result lineage must identify the executed artifact')
        elif spec['kind'] == 'csv_projection' and set(spec) == {'kind', 'receipt_id', 'columns'}:
            expected_rows = _projected_rows(root, spec, receipts)
            for ordinal, (expected, actual) in enumerate(zip(expected_rows, _rows(root, path), strict=True), 1):
                if actual != expected:
                    raise ValueError(f'{path}: CSV projection does not match executed lineage at row {ordinal}')
        elif spec['kind'] == 'xlsx_projection' and set(spec) == {'kind', 'sheets'}:
            _check_workbook(root, path, spec['sheets'], receipts)
        else:
            raise ValueError(f'{path}: unsupported result output lineage')
    values = row.get('values', {})
    if not isinstance(values, dict):
        raise ValueError('display values must be an object')
    for name, value in values.items():
        if not isinstance(value, dict) or not all(isinstance(value.get(key), str) and value[key].strip()
                                                  for key in ('display', 'unit', 'condition')):
            raise ValueError(f'{name}: display, unit and condition required for result lineage')
        if value['display'] != _expected_value(root, value['lineage'], receipts):
            raise ValueError(f'{name}: displayed value differs from recomputed result lineage')
