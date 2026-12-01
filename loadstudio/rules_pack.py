"""Single versioned source of XPO rule data, shared by the Python engine and the future browser engine.

The pack holds data only (catalog references, aliases, codes, defaults, labels). The algorithms that
apply it stay in code and are verified by tests; nothing in the pack is executed.
"""
from __future__ import annotations
import hashlib
import json
from datetime import time as Time
from decimal import Decimal
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

ROOT = Path(__file__).resolve().parents[1]
PACK_PATH = ROOT / 'rules' / 'xpo-rules-pack.json'
Service = Literal['FTL', 'GROUPAGE', 'RIGID']
Action = Literal['PICKUP', 'DELIVERY']
SWITCHES = ('defaults', 'lg', 'diversey', 'danone', 'loreal', 'pepco', 'norauto', 'goods', 'centers')


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)


class TemplateAudit(Strict):
    path: str
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')


class DefaultRules(Strict):
    revision: int = Field(ge=1)
    reason: str
    notes: dict[str, str]
    enabled: list[str]


class Customers(Strict):
    aliases: dict[str, str]
    goods: dict[str, tuple[str, str]]
    goods_require_adr: list[str]
    refrigerated_not_ok: list[str]


class LocalityAlias(Strict):
    country: str
    locality: str
    postcode: str


class Centers(Strict):
    codes: dict[str, str]
    portuguese: list[str]
    locality_aliases: list[LocalityAlias]


class VehicleAlias(Strict):
    vehicle: str
    body: str


class Services(Strict):
    codes: dict[str, Service]
    vehicle_aliases: dict[str, VehicleAlias]
    code_weights_kg: dict[str, Decimal]


class Defaults(Strict):
    vehicle: str
    no_default_vehicle_services: list[Service]
    trailer_body: str
    ftl_full_length_vehicles: list[str]
    ftl_linear_meters: Decimal
    euro_pallet_linear_meters: Decimal
    dimension_width_divisor_m: Decimal
    rigid_forbidden_vehicles: list[str]


class LgGroupage(Strict):
    customer: str
    switch: str
    service: Service
    weight_kg: Decimal
    linear_meters_without_packages: Decimal


class DiverseyIllescas(Strict):
    customer: str
    switch: str
    origin_locality: str
    adr: StrictBool
    palletized: StrictBool
    pickup_start: Time
    pickup_end: Time
    delivery_offset_days: int = Field(ge=0, le=7)
    delivery_start: Time


class NonAdr(Strict):
    customer: str
    switch: str
    palletized: StrictBool | None


class PepcoFtl(Strict):
    customer: str
    switch: str
    applies_to_services: list[Service | None]
    service: Service
    weight_kg: Decimal
    linear_meters: Decimal
    pickup_start: Time
    delivery_offset_days: int = Field(ge=0, le=7)
    delivery_start: Time
    delivery_end: Time


class NorautoFill(Strict):
    service: Service
    weight_kg: Decimal
    linear_meters: Decimal
    adr: StrictBool
    palletized: StrictBool


class NorautoMultidrop(Strict):
    customer: str
    switch: str
    service_code: str
    applies_to_services: list[Service | None]
    stop_count: int
    intermediate_action: Action
    countries: list[str]
    origin_localities: list[str]
    intermediate_localities: list[str]
    intermediate_center_localities: dict[str, list[str]]
    destination_localities: list[str]
    fill: NorautoFill


class SebNote(Strict):
    customer: str
    requires_origin_center: str


class CustomerRules(Strict):
    lg_groupage: LgGroupage
    diversey_illescas: DiverseyIllescas
    non_adr: list[NonAdr]
    pepco_ftl: PepcoFtl
    norauto_multidrop: NorautoMultidrop
    seb_note: SebNote


class Labels(Strict):
    origin: tuple[str, str]
    destination: tuple[str, str]
    type: tuple[str, str]
    goods: tuple[str, str]
    pickup: tuple[str, str]
    delivery: tuple[str, str]
    client_price: tuple[str, str]
    market_price: tuple[str, str]
    stop: tuple[str, str]
    stop_pickup: tuple[str, str]
    stop_delivery: tuple[str, str]


class Tsv(Strict):
    columns: Literal[26]
    cargo_type: str
    portuguese_postcode_digits: int
    comment_column: int
    price_column: int
    comment_max_chars: int
    comment_labels: dict[str, str]
    option_columns: dict[str, int]


class Output(Strict):
    pending: str
    pending_short: str
    unknown: str
    currency_suffix: str
    note_prefix: str
    reference_prefix: str
    service_text: dict[Service, str]
    service_tsv: dict[Service, str]
    type_flags: dict[str, str]
    labels: Labels
    tsv: Tsv
    market_rounding_eur: Decimal


class Validation(Strict):
    forbidden_countries: list[str]
    postcode_patterns: dict[str, str]
    postcode_pattern_other: str
    locality_max_chars: int = Field(ge=1, le=200)
    formula_prefixes: list[str]
    control_chars: list[str]


class Parsing(Strict):
    months: list[list[str]]
    goods: dict[str, tuple[str, str]]
    labels: dict[str, str]
    yes_no: dict[str, StrictBool]
    services: dict[str, Service]
    fote_service_codes: list[str]
    xlsx_field_map: dict[str, str]
    xlsx_import_fields: list[str]
    max_batch_loads: int = Field(ge=1, le=500)


class RulesPack(Strict):
    schema_: Literal['xpo-rules-pack@1'] = Field(alias='schema')
    pack_version: str = Field(pattern=r'^[0-9]+\.[0-9]+\.[0-9]+$')
    effective_date: str
    source: str
    pending_decisions: str
    template_audit: TemplateAudit
    default_rules: DefaultRules
    countries: dict[str, str]
    customers: Customers
    centers: Centers
    services: Services
    defaults: Defaults
    customer_rules: CustomerRules
    output: Output
    validation: Validation
    parsing: Parsing

    @model_validator(mode='after')
    def coherent(self):
        ids = set(self.customers.aliases.values())
        cr = self.customer_rules
        referenced = {cr.lg_groupage.customer, cr.diversey_illescas.customer, cr.pepco_ftl.customer,
                      cr.norauto_multidrop.customer, cr.seb_note.customer, *(r.customer for r in cr.non_adr),
                      *self.customers.goods, *self.customers.goods_require_adr, *self.customers.refrigerated_not_ok,
                      *self.default_rules.notes}
        if referenced - ids:
            raise ValueError(f'Clientes sin alias exacto: {sorted(referenced - ids)}')
        switches = {cr.lg_groupage.switch, cr.diversey_illescas.switch, cr.pepco_ftl.switch, cr.norauto_multidrop.switch,
                    *(r.switch for r in cr.non_adr)}
        if tuple(self.default_rules.enabled) != SWITCHES or switches - set(SWITCHES):
            raise ValueError('Switches de reglas desconocidos o fuera de orden')
        if set(self.centers.portuguese) - set(self.centers.codes):
            raise ValueError('Centro portugues sin codigo')
        tsv = self.output.tsv
        used = [tsv.comment_column, tsv.price_column, *tsv.option_columns.values()]
        if len(used) != len(set(used)) or any(not 13 <= c < tsv.columns for c in used):
            raise ValueError('Columnas TSV solapadas o fuera de N:Z')
        if len(self.parsing.months) != 12:
            raise ValueError('Se requieren 12 meses')
        known_codes = set(self.services.codes) | {cr.norauto_multidrop.service_code}
        if set(self.parsing.fote_service_codes) != known_codes:
            raise ValueError('Codigos de servicio FOTE sin regla o reglas sin codigo reconocible')
        return self


def load_pack(path: Path = PACK_PATH, root: Path = ROOT) -> tuple[RulesPack, dict]:
    raw = json.loads(path.read_text(encoding='utf-8'))
    pack = RulesPack.model_validate(raw)
    audit_path = root / pack.template_audit.path
    digest = hashlib.sha256(audit_path.read_bytes()).hexdigest()
    if digest != pack.template_audit.sha256:
        raise ValueError('La plantilla auditada no coincide con el hash del paquete de reglas')
    audit = json.loads(audit_path.read_text(encoding='utf-8'))
    return pack, audit


PACK, AUDIT = load_pack()
