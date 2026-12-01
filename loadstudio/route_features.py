"""Explicit route stops and dimensional metrage; no inferred intermediate sites.

Center codes, aliases and the Norauto itinerary come from rules/xpo-rules-pack.json.
"""
from decimal import ROUND_HALF_UP, Decimal
from .models import Issue
from .rules_pack import PACK

CENTER_CODES = dict(PACK.centers.codes)
PORTUGUESE_CENTERS = set(PACK.centers.portuguese)
LOCALITY_CODES = {(a.country, a.locality): a.postcode for a in PACK.centers.locality_aliases}
NORAUTO = PACK.customer_rules.norauto_multidrop
DIMENSION_DIVISOR = PACK.defaults.dimension_width_divisor_m


def route_places(load):
    return [('origin',load.origin)]+[(f'intermediate_stops.{i}.place',s.place) for i,s in enumerate(load.intermediate_stops)]+[('destination',load.destination)]

def dimension_meters(load):
    """The confirmed physical footprint divided by the trailer width, not an FTL conversion."""
    if load.service != 'GROUPAGE' or not load.dimensions_confirmed or not load.packages:
        return None
    return (sum(p.length_m*p.width_m*p.quantity for p in load.packages)/DIMENSION_DIVISOR).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)

def norauto_matches(load, normalize):
    if normalize(load.customer)!=NORAUTO.customer or normalize(load.service_code)!=NORAUTO.service_code:return False
    if load.service not in NORAUTO.applies_to_services:return False
    if load.stop_count!=NORAUTO.stop_count or len(load.intermediate_stops)!=NORAUTO.stop_count-2:return False
    stop=load.intermediate_stops[0]
    if stop.action!=NORAUTO.intermediate_action:return False
    if any(normalize(p.country) not in NORAUTO.countries for _,p in route_places(load)):return False
    origin=normalize(load.origin.locality) in NORAUTO.origin_localities
    locality=normalize(stop.place.locality)
    middle=locality in NORAUTO.intermediate_localities or normalize(stop.place.center) in NORAUTO.intermediate_center_localities.get(locality,())
    final=normalize(load.destination.locality) in NORAUTO.destination_localities
    return origin and middle and final

def route_issues(load):
    result=[]
    def error(field,msg):result.append(Issue(field=field,message=msg,severity='error'))
    if load.stop_count != 2+len(load.intermediate_stops):
        error('stop_count','El numero de paradas no coincide con el itinerario: completar todas las paradas intermedias')
    previous=load.pickup.date
    for i,stop in enumerate(load.intermediate_stops):
        key=f'intermediate_stops.{i}.window.date'
        if not stop.window.date:error(key,'Fecha de parada intermedia necesaria')
        elif previous and stop.window.date<previous:error(key,'Paradas fuera de orden cronologico')
        if stop.window.date:previous=stop.window.date
    if previous and load.delivery.date and load.delivery.date<previous:
        error('delivery.date','La descarga final es anterior a una parada intermedia')
    return result
