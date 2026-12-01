"""T-018: the rules pack is the single source of XPO rule data (synthetic checks only)."""
import copy
import json
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from loadstudio import engine, ingest, route_features
from loadstudio.rules_pack import PACK, PACK_PATH, ROOT, RulesPack, load_pack

RAW = json.loads(PACK_PATH.read_text(encoding='utf-8'))


def test_pack_loads_and_pins_audited_template():
    assert PACK.schema_ == 'xpo-rules-pack@1'
    assert PACK.template_audit.path == 'evidence/template-audit.json'
    assert engine.HEADERS == engine.AUDIT['headers'] and len(engine.HEADERS) == PACK.output.tsv.columns == 26


def test_engine_constants_come_from_pack():
    assert engine.DEFAULT_RULES.notes == RAW['default_rules']['notes']
    assert list(engine.DEFAULT_RULES.enabled) == RAW['default_rules']['enabled']
    assert engine.COUNTRIES == RAW['countries']
    assert route_features.CENTER_CODES == RAW['centers']['codes']
    assert ingest.LABELS == RAW['parsing']['labels']
    assert ingest.IMPORT_FIELDS == set(RAW['parsing']['xlsx_import_fields'])


def test_unknown_fields_are_rejected():
    raw = copy.deepcopy(RAW); raw['customer_rules']['pepco_ftl']['weight_tonnes'] = '12'
    with pytest.raises(ValidationError):
        RulesPack.model_validate(raw)


def test_rule_for_customer_without_alias_is_rejected():
    raw = copy.deepcopy(RAW); raw['customer_rules']['lg_groupage']['customer'] = 'NEW_CLIENT'
    with pytest.raises(ValidationError, match='alias'):
        RulesPack.model_validate(raw)


def test_unknown_switch_is_rejected():
    raw = copy.deepcopy(RAW); raw['customer_rules']['non_adr'][0]['switch'] = 'eval'
    with pytest.raises(ValidationError, match='Switches'):
        RulesPack.model_validate(raw)


def test_overlapping_tsv_columns_are_rejected():
    raw = copy.deepcopy(RAW); raw['output']['tsv']['option_columns']['alert'] = 24
    with pytest.raises(ValidationError, match='TSV'):
        RulesPack.model_validate(raw)


def test_fote_codes_must_match_rules():
    raw = copy.deepcopy(RAW); raw['parsing']['fote_service_codes'].append('XX999')
    with pytest.raises(ValidationError, match='FOTE'):
        RulesPack.model_validate(raw)


def test_audit_hash_mismatch_is_rejected(tmp_path):
    (tmp_path / 'evidence').mkdir(); (tmp_path / 'rules').mkdir()
    audit = (ROOT / 'evidence/template-audit.json').read_bytes()
    (tmp_path / 'evidence/template-audit.json').write_bytes(audit + b'\n')
    (tmp_path / 'rules/xpo-rules-pack.json').write_text(PACK_PATH.read_text(encoding='utf-8'), encoding='utf-8')
    with pytest.raises(ValueError, match='hash'):
        load_pack(tmp_path / 'rules/xpo-rules-pack.json', tmp_path)


def test_no_rule_literals_duplicated_in_code():
    """Customer ids, center names, goods and labels must live only in the pack."""
    literals = {*RAW['customers']['aliases'], *RAW['customers']['aliases'].values(),
                *RAW['centers']['codes'], *RAW['centers']['codes'].values(),
                *(g for pair in RAW['customers']['goods'].values() for g in pair),
                *RAW['output']['service_tsv'].values(), RAW['output']['tsv']['cargo_type'], RAW['output']['pending']}
    # Output labels are checked in the renderer only: ingest.py legitimately reads FOTE's own
    # English section headers (Origin/Destination/Delivery), which are input format, not output contract.
    output_labels = {l for pair in RAW['output']['labels'].values() for l in pair}
    sources = {p.name: p.read_text(encoding='utf-8') for p in (ROOT / 'loadstudio').glob('*.py') if p.name != 'rules_pack.py'}
    quoted = lambda lit, src: re.search(r"""['"]""" + re.escape(lit) + r"""['"]""", src)
    found = sorted((name, lit) for name, src in sources.items() for lit in literals if quoted(lit, src))
    found += sorted(('engine.py', lit) for lit in output_labels if quoted(lit, sources['engine.py']))
    assert not found, found
