"""Inference-only input builder for the symmetric, 16-channel maskco_base model."""
import numpy as np

from profit_core import partial_batch,route_edges

CUSTOMERS=frozenset(range(1,101))

class BaseInferenceInputs:
    """Keep instance features and the latest unmasked route adjacency within one task."""
    def __init__(self,task):
        self.task=task
        self.features=None
        self.routes=None
        self.adjacency=None

    def build(self,routes,removed):
        removed=set(removed)
        if not removed or not removed<=CUSTOMERS:
            raise ValueError("a nonempty subset of original customers must be masked")
        immutable=tuple(tuple(r) for r in routes)
        if self.features is None:
            first,_=partial_batch(self.task,immutable,removed,"maskco_base")
            self.features=first["features"][0].copy()
            self.features[:,10]=1.
        else:
            self.task.evaluate(immutable)
        if immutable!=self.routes:
            edges=np.asarray(route_edges(immutable),dtype=np.intp)
            a,b=edges.T
            full=np.zeros((101,101),np.float32)
            np.add.at(full,(a,b),1)
            np.add.at(full,(b,a),1)
            self.routes,self.adjacency=immutable,full
        ids=np.fromiter(removed,dtype=np.intp,count=len(removed))
        features=self.features.copy()
        features[ids,10]=0.
        adjacency=self.adjacency.copy()
        adjacency[ids,:]=0.
        adjacency[:,ids]=0.
        timestep=np.array([adjacency[1:].sum()/200],np.float32)
        return dict(features=features[None],adjacency=adjacency[None],timestep=timestep)

