"""Pre-decision topology interface for an unapproved archival ranking study."""
from collections import Counter
from dataclasses import dataclass

FEATURE_NAMES=('touched_route_fraction','removed_route_HHI','emptied_route_fraction','removed_adjacent_pair_fraction')
CASES=('r101','r201','rc101','rc201')


@dataclass(frozen=True)
class FeatureInput:
    source_routes:tuple
    removed:tuple

    @classmethod
    def from_mapping(cls,record):
        if set(record)!= {'source_routes','removed'}:
            raise ValueError('Only pre-decision source_routes and removed are feature inputs')
        source=tuple(tuple(route) for route in record['source_routes'])
        removed=tuple(record['removed'])
        if not source or any(not route for route in source):raise ValueError('nonempty source routes required')
        customers=[node for route in source for node in route]
        if len(customers)!=len(set(customers)):raise ValueError('source coverage contains duplicates')
        if len(removed)<2 or len(removed)!=len(set(removed)) or not set(removed)<=set(customers):
            raise ValueError('distinct removed customers must belong to source')
        return cls(source,removed)


def topology_features(sample):
    """Count properties of stored source routes; do not repair or score routes."""
    selected=frozenset(sample.removed);m=len(selected)
    route_counts=[sum(node in selected for node in route) for route in sample.source_routes]
    touched=sum(count>0 for count in route_counts)
    concentration=sum(count*count for count in route_counts)/(m*m)
    emptied=sum(count==len(route) for route,count in zip(sample.source_routes,route_counts))
    adjacent=sum(a in selected and b in selected for route in sample.source_routes for a,b in zip(route,route[1:]))
    return (touched/m,concentration,emptied/m,adjacent/(m-1))


@dataclass(frozen=True)
class ArchivedLabel:
    delta_U:float
    quality_gain_U:float
    distance_gain_U:float
    refrigeration_gain_U:float
    candidate_record:str
    audit_level:str


def fixed_case_split(heldout_case):
    if heldout_case not in CASES:raise ValueError('only the four authorized original train cases')
    return tuple(case for case in CASES if case!=heldout_case),(heldout_case,)


@dataclass(frozen=True)
class GroupProvenance:
    group_id:str
    case:str
    source_signature:tuple
    candidate_signatures:frozenset


def purge_overlapping_train_groups(training,heldout):
    """Return full group IDs to exclude, using identity only, never label values."""
    held_sources={group.source_signature for group in heldout}
    held_candidates=set().union(*(group.candidate_signatures for group in heldout))
    return tuple(group.group_id for group in training if group.source_signature in held_sources or
                 not group.candidate_signatures.isdisjoint(held_candidates))
