"""One deterministic rules/formatting implementation for every input adapter."""
from __future__ import annotations
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import html
import json
import re
import unicodedata
from pathlib import Path
from .models import Load, Issue, Rules, CorridorRate
from .route_features import CENTER_CODES, PORTUGUESE_CENTERS, LOCALITY_CODES, route_places, dimension_meters, norauto_matches, route_issues
from .rules_pack import PACK, AUDIT, ROOT

# All rule data comes from rules/xpo-rules-pack.json; this module only applies it.
HEADERS = AUDIT['headers']
CATALOG = {k:[row[0] for row in v if row and row[0] is not None] for k,v in AUDIT['catalogs'].items()}
DEFAULT_RULES = Rules(revision=PACK.default_rules.revision, reason=PACK.default_rules.reason, notes=dict(PACK.default_rules.notes),
                      enabled={k:True for k in PACK.default_rules.enabled})
COUNTRIES=dict(PACK.countries)
NOTES_KEYS=set(DEFAULT_RULES.notes)
CUSTOMER_ALIASES=dict(PACK.customers.aliases)
CR=PACK.customer_rules
DEF=PACK.defaults
OUT=PACK.output
VAL=PACK.validation
SPAIN,PORTUGAL=COUNTRIES['ES'],COUNTRIES['PT']


def normalized(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(s or '')) if not unicodedata.combining(c)).upper().strip()

def client_id(s):
    return CUSTOMER_ALIASES.get(normalized(s))

def check_rules(rules):
    if set(rules.notes)!=NOTES_KEYS or set(rules.enabled)!=set(DEFAULT_RULES.enabled):
        raise ValueError('No se pueden introducir clientes ni reglas ejecutables arbitrarias')
    for note in rules.notes.values():
        if len(note)>500 or any(c in note for c in '\r\n\t<>'):
            raise ValueError('Nota invalida: una linea, maximo 500 caracteres, sin HTML')

def rule_apply(raw: Load, rules: Rules):
    check_rules(rules)
    load=raw.model_copy(deep=True);provenance={};issues=[]
    def fill(obj,attr,value,key,rule):
        if any(key==f or key.startswith(f+'.') for f in load.blocked_fields): return
        if value is not None and getattr(obj,attr) is None:
            setattr(obj,attr,value);provenance[key]={'source':'rule','rule_id':rule,'revision':rules.revision}
    for label,p in route_places(load):
        if p.country in COUNTRIES: p.country=COUNTRIES[p.country]
        if rules.enabled['centers']:
            center=normalized(p.center)
            expected_country=PORTUGAL if center in PORTUGUESE_CENTERS else SPAIN
            if center in CENTER_CODES and p.country and p.country!=expected_country:
                issues.append(Issue(field=label+'.country',message='Pais incompatible con el centro identificado: revisar la contradiccion',severity='error'))
            else:
                fill(p,'postcode',CENTER_CODES.get(center),label+'.postcode','center_exact')
                fill(p,'postcode',LOCALITY_CODES.get((normalized(p.country),normalized(p.locality))),label+'.postcode','locality_confirmed_alias')
    fill(load,'service',PACK.services.codes.get(normalized(load.service_code)),'service','service_exact')
    alias=PACK.services.vehicle_aliases.get(normalized(load.vehicle))
    if alias: load.vehicle=alias.vehicle;fill(load,'body',alias.body,'body','equipment_exact')
    if rules.enabled['defaults']:
        if load.service not in DEF.no_default_vehicle_services: fill(load,'vehicle',DEF.vehicle,'vehicle','default_trailer')
        if load.vehicle == DEF.vehicle: fill(load,'body',DEF.trailer_body,'body','default_body')
    if load.service=='FTL' and load.vehicle in DEF.ftl_full_length_vehicles:
        fill(load,'linear_meters',DEF.ftl_linear_meters,'linear_meters','ftl_length')
    # C-005 (docs/rule-conflicts.md): service-code weight kept until the operator decides.
    fill(load,'weight_kg',PACK.services.code_weights_kg.get(load.service_code),'weight_kg','ntie1_weight')
    cid=client_id(load.customer)
    if rules.enabled[CR.norauto_multidrop.switch] and norauto_matches(load,normalized):
        for attr,value in CR.norauto_multidrop.fill.model_dump().items():
            fill(load,attr,value,attr,'norauto_exact_multidrop')
    if load.service=='GROUPAGE' and load.packages:
        calculated=dimension_meters(load)
        if load.linear_meters is None:
            if calculated is None:issues.append(Issue(field='dimensions_confirmed',message='Confirmar las dimensiones antes de calcular ML; no se sustituye por un fallback',severity='error'))
            else:fill(load,'linear_meters',calculated,'linear_meters','confirmed_dimensions')
        elif calculated is not None and load.linear_meters!=calculated:
            issues.append(Issue(field='linear_meters',message='ML explicitos distintos del calculo por dimensiones: se conserva el dato actual para revision'))
    if load.service=='GROUPAGE' and not load.packages and load.euro_pallets_confirmed and load.pallets is not None:
        fill(load,'linear_meters',Decimal(load.pallets)*DEF.euro_pallet_linear_meters,'linear_meters','euro_pallets')
    lg=CR.lg_groupage
    if cid==lg.customer and load.service==lg.service and rules.enabled[lg.switch]:
        fill(load,'weight_kg',lg.weight_kg,'weight_kg','lg_weight_missing')
        if not load.packages:fill(load,'linear_meters',lg.linear_meters_without_packages,'linear_meters','lg_length_missing')
    dv=CR.diversey_illescas
    if cid==dv.customer and normalized(load.origin.locality)==dv.origin_locality and rules.enabled[dv.switch]:
        if load.adr is False: issues.append(Issue(field='adr',message='Excepcion a Diversey ADR: revisar expresamente antes de copiar'))
        fill(load,'adr',dv.adr,'adr','diversey_adr');fill(load,'palletized',dv.palletized,'palletized','diversey_palletized')
        # Only fill a wholly absent time window. Never mix an explicit time with a historical endpoint.
        if load.pickup.start is None:
            fill(load.pickup,'start',dv.pickup_start,'pickup.start','diversey_times')
            if load.pickup.start is not None:fill(load.pickup,'end',dv.pickup_end,'pickup.end','diversey_times')
        if load.delivery.date is None and load.pickup.date: fill(load.delivery,'date',load.pickup.date+timedelta(days=dv.delivery_offset_days),'delivery.date','diversey_nextday')
        fill(load.delivery,'start',dv.delivery_start,'delivery.start','diversey_time_missing')
    non_adr=next((r for r in CR.non_adr if r.customer==cid),None)
    if non_adr and rules.enabled[non_adr.switch]:
        fill(load,'adr',False,'adr','client_nonadr')
        if non_adr.palletized is not None: fill(load,'palletized',non_adr.palletized,'palletized','client_palletized')
    pp=CR.pepco_ftl
    if cid==pp.customer and rules.enabled[pp.switch] and load.service in pp.applies_to_services:
        fill(load,'service',pp.service,'service','pepco_ftl');fill(load,'weight_kg',pp.weight_kg,'weight_kg','pepco_weight')
        fill(load,'linear_meters',pp.linear_meters,'linear_meters','pepco_length')
        fill(load.pickup,'start',pp.pickup_start,'pickup.start','pepco_time')
        if load.delivery.date is None and load.pickup.date: fill(load.delivery,'date',load.pickup.date+timedelta(days=pp.delivery_offset_days),'delivery.date','pepco_nextday')
        if load.delivery.start is None:
            fill(load.delivery,'start',pp.delivery_start,'delivery.start','pepco_times')
            if load.delivery.start is not None:fill(load.delivery,'end',pp.delivery_end,'delivery.end','pepco_times')
    if cid==CR.norauto_multidrop.customer and load.service_code==CR.norauto_multidrop.service_code and not norauto_matches(load,normalized): issues.append(Issue(field='service',message='Norauto NT014 no coincide con el itinerario confirmado: no se aplica el patron'))
    if rules.enabled['goods']:
        goods=PACK.customers.goods
        if load.goods_es is None and load.goods_en is None and cid in goods:
            if cid not in PACK.customers.goods_require_adr or load.adr is True:
                fill(load,'goods_es',goods[cid][0],'goods_es','client_goods');fill(load,'goods_en',goods[cid][1],'goods_en','client_goods')
    # C-004 (docs/rule-conflicts.md): refrigerated default kept until the operator decides.
    if 'refrigerated_ok' not in load.options: load.options['refrigerated_ok']=cid not in PACK.customers.refrigerated_not_ok
    note=rules.notes.get(cid,'')
    if cid==CR.seb_note.customer and normalized(load.origin.center)!=CR.seb_note.requires_origin_center:
        note='';issues.append(Issue(field='origin.center',message='Nota SEB requiere centro DHL Ontigola confirmado'))
    if cid is None and load.customer: issues.append(Issue(field='customer',message='Cliente sin reglas particulares: no se extrapolan notas'))
    for path,value in flatten(raw.model_dump(mode='json')).items():
        if value is not None and path not in provenance: provenance[path]={'source':'input'}
    return load,provenance,issues,note


def validate(load: Load):
    issues=[]
    def error(field,message): issues.append(Issue(field=field,message=message,severity='error'))
    for field in load.blocked_fields: error(field,'Conflicto de origen pendiente: corregir este campo manualmente')
    for field,value in [('reference',load.reference),('service',load.service),('pickup.date',load.pickup.date),('delivery.date',load.delivery.date),('goods_es',load.goods_es),('goods_en',load.goods_en)]:
        if value is None or value=='': error(field,'Campo necesario por confirmar')
    for side,p in route_places(load):
        if p.country not in CATALOG['NombresPaises'] or p.country in VAL.forbidden_countries: error(side+'.country','Pais no confirmado o fuera de catalogo')
        if not p.locality or len(p.locality)>VAL.locality_max_chars: error(side+'.locality',f'Localidad necesaria, maximo {VAL.locality_max_chars} caracteres')
        pattern=VAL.postcode_patterns.get(p.country,VAL.postcode_pattern_other)
        if not p.postcode or not re.fullmatch(pattern,p.postcode): error(side+'.postcode','Codigo postal ausente o incompatible con el pais')
    issues.extend(route_issues(load))
    if load.vehicle not in CATALOG['NombresVehiculos']: error('vehicle','Vehiculo fuera del catalogo real')
    if load.service=='RIGID' and load.vehicle in DEF.rigid_forbidden_vehicles: error('vehicle','Un servicio rigido no se asigna a un trailer')
    if load.weight_kg is None or load.weight_kg<=0: error('weight_kg','Peso real por confirmar (no capacidad del camion)')
    if load.linear_meters is None or load.linear_meters<=0: error('linear_meters','Metros lineales por confirmar')
    if load.pickup.date and load.delivery.date and load.delivery.date<load.pickup.date: error('delivery.date','Descarga anterior a recogida')
    if load.adr is None: issues.append(Issue(field='adr',message='ADR no confirmado: se deja vacio, no se interpreta como N'))
    for key,value in flatten(load.model_dump(mode='json')).items():
        if isinstance(value,str) and (any(c in value for c in VAL.control_chars) or value.lstrip().startswith(tuple(VAL.formula_prefixes))):
            error(key,'Valor con controles o formula de hoja de calculo: revisar, no se ejecuta')
    return issues

def flatten(d,prefix=''):
    out={}
    for k,v in d.items():
        key=prefix+k
        if isinstance(v,dict):out.update(flatten(v,key+'.'))
        elif isinstance(v,list):out.update(flatten({str(i):item for i,item in enumerate(v)},key+'.'))
        else:out[key]=v
    return out

def amount(v,places=None):
    if v is None:return OUT.pending
    v=Decimal(v)
    if places is not None: v=v.quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
    text=format(v,'f')
    if places is None and '.' in text:text=text.rstrip('0').rstrip('.')
    return text.replace('.',',')

def window(w):
    result=w.date.strftime('%d/%m/%Y') if w.date else OUT.pending
    if w.start:result+=', '+w.start.strftime('%H:%M')
    if w.end:result+='\u2013'+w.end.strftime('%H:%M')
    return result

def estimate(load, rates):
    # Corridor table describes direct routes; never price a multistop as direct.
    if load.intermediate_stops or load.stop_count!=2:return None,[]
    if load.adr is None or not load.pickup.date or not load.weight_kg or not load.linear_meters: return None,[]
    matches=[]
    for r in rates:
        if (load.origin.country==r.origin_country and (load.origin.postcode or '').startswith(r.origin_prefix)
            and load.destination.country==r.destination_country and (load.destination.postcode or '').startswith(r.destination_prefix)
            and load.service==r.service and load.vehicle==r.vehicle and load.adr==r.adr
            and load.weight_kg<=r.max_weight_kg and load.linear_meters<=r.max_linear_meters
            and r.valid_from<=load.pickup.date<=r.valid_until):
            if r.per_km_eur and load.distance_km is None:continue
            value=r.base_eur+r.extras_eur+r.per_km_eur*(load.distance_km or 0)
            matches.append((len(r.origin_prefix)+len(r.destination_prefix),value,r))
    if not matches:return None,[]
    best=max(x[0] for x in matches); selected=[x for x in matches if x[0]==best]
    values=sorted(x[1] for x in selected);n=len(values)
    median=values[n//2] if n%2 else (values[n//2-1]+values[n//2])/2
    step=OUT.market_rounding_eur
    price=(median/step).quantize(Decimal(1),rounding=ROUND_HALF_UP)*step
    return price,[{'id':x[2].id,'source':x[2].source,'value':str(x[1])} for x in selected]

def render(raw: Load, rules: Rules=DEFAULT_RULES, rates=(), reviewed=False):
    load,provenance,issues,note=rule_apply(raw,rules);issues+=validate(load)
    market,basis=estimate(load,rates)
    L=OUT.labels;U=OUT.unknown;euro=OUT.currency_suffix
    route_title=' \u2192 '.join((p.locality or U).upper() for _,p in route_places(load))
    header=f"{load.pickup.date.strftime('%d/%m/%Y') if load.pickup.date else OUT.pending_short} \u2014 {route_title} \u2014 {OUT.reference_prefix}{load.reference or U}"
    types=[OUT.service_text.get(load.service,OUT.pending_short),load.vehicle or '',load.body or '']
    vehicle=' '.join(x for x in types[1:] if x)
    type_line=' \u00b7 '.join([types[0],vehicle]+([amount(load.weight_kg/1000)+' t'] if load.weight_kg is not None else [])+([amount(load.linear_meters)+' m'] if load.linear_meters is not None else [])+([OUT.type_flags['adr']] if load.adr is True else [])+([OUT.type_flags['palletized']] if load.palletized is True else []))
    fields=[(*L.origin,load.origin.postcode or U),(*L.destination,load.destination.postcode or U),(*L.type,type_line),
            (*L.goods,(load.goods_es or U)+' / '+(load.goods_en or U)),(*L.pickup,window(load.pickup)),(*L.delivery,window(load.delivery)),
            (*L.client_price,amount(load.client_price_eur,2)+(euro if load.client_price_eur is not None else '')),
            (*L.market_price,amount(market)+(euro if market is not None else ''))]
    # Stops keep route order; only postcodes appear in their address fields.
    if load.intermediate_stops:
        fields[1:1]=[(L.stop[0].format(n=i+1),L.stop[1].format(n=i+1),stop.place.postcode or U) for i,stop in enumerate(load.intermediate_stops)]
        delivery_index=next(i for i,f in enumerate(fields) if f[1]==L.delivery[1])
        stop_label=lambda stop:L.stop_pickup if stop.action=='PICKUP' else L.stop_delivery
        fields[delivery_index:delivery_index]=[(stop_label(stop)[0].format(n=i+1),stop_label(stop)[1].format(n=i+1),window(stop.window)) for i,stop in enumerate(load.intermediate_stops)]
    def md_escape(v):return re.sub(r'([\\`*_{}\[\]<>])',r'\\\1',str(v))
    md='**'+md_escape(header)+'**\n'+'\n'.join(f'**{es}** / *{en}*: {md_escape(value)}' for es,en,value in fields)
    plain=header+'\n'+'\n'.join(f'{es} / {en}: {value}' for es,en,value in fields)
    rich='<strong>'+html.escape(header)+'</strong><br>'+'<br>'.join(f'<strong>{html.escape(es)}</strong> / <em>{en}</em>: {html.escape(value)}' for es,en,value in fields)
    # C-001 (docs/rule-conflicts.md): note after both prices until the operator decides.
    if note:md+='\n'+OUT.note_prefix+md_escape(note);plain+='\n'+OUT.note_prefix+note;rich+='<br>'+OUT.note_prefix+html.escape(note)
    T=OUT.tsv;pt_digits=T.portuguese_postcode_digits
    row=['']*T.columns
    row[:13]=[load.reference or '',load.pickup.date.strftime('%d/%m/%Y') if load.pickup.date else '',load.origin.country or '',(load.origin.postcode or '')[:pt_digits] if load.origin.country==PORTUGAL else load.origin.postcode or '',load.origin.locality or '',load.destination.country or '',(load.destination.postcode or '')[:pt_digits] if load.destination.country==PORTUGAL else load.destination.postcode or '',load.destination.locality or '',OUT.service_tsv.get(load.service,''),load.vehicle or '',T.cargo_type,amount(load.weight_kg/1000) if load.weight_kg is not None else '',amount(load.linear_meters) if load.linear_meters is not None else '']
    sn=lambda v: 'S' if v is True else 'N' if v is False else ''
    row[13:15]=[sn(load.adr),sn(load.palletized)]
    for key,index in T.option_columns.items():row[index]=sn(load.options.get(key))
    CL=T.comment_labels
    def comment(label,w):
        if not w.date:return ''
        s=f'{label}: '+w.date.strftime('%d/%m/%Y')
        if w.start:s+=(CL['from'] if w.end else CL['at'])+w.start.strftime('%H:%M')
        if w.end:s+=CL['to']+w.end.strftime('%H:%M')
        return s+'.'
    intermediate_comments=[]
    for i,stop in enumerate(load.intermediate_stops):
        label=CL['stop'].format(n=i+1,action=CL[stop.action],postcode=stop.place.postcode or U,locality=stop.place.locality or U)
        intermediate_comments.append(comment(label,stop.window))
    row[T.comment_column]=' '.join(filter(None,[comment(CL['pickup'],load.pickup),*intermediate_comments,comment(CL['delivery'],load.delivery)]))
    if len(row[T.comment_column])>T.comment_max_chars:issues.append(Issue(field='intermediate_stops',message=f'Comentarios superan {T.comment_max_chars} caracteres; no se truncan paradas',severity='error'))
    row[T.price_column]=''
    can_export=reviewed and not any(i.severity=='error' for i in issues)
    fingerprint=hashlib.sha256(json.dumps(load.model_dump(mode='json',exclude={'source_hash'}),sort_keys=True,ensure_ascii=True).encode()).hexdigest()
    return {'load':load.model_dump(mode='json'),'provenance':provenance,'issues':[i.model_dump() for i in issues],
            'markdown':md,'plain':plain,'html':rich,'tsv':'\t'.join(row) if can_export else None,'columns':row,
            'can_export':can_export,'reviewed':reviewed,'rules_revision':rules.revision,'fingerprint':fingerprint,'market_basis':basis,
            'status':'REVIEWED' if can_export else 'DRAFT'}
