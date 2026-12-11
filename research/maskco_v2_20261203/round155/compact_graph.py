"""Run each sparse layer with four neighbors and three rotations per direction."""

import fast_graph


def configure():
    fast_graph.NEIGHBORS = 4
    fast_graph.ROTATIONS = 3


def graph_worker(connection, row):
    configure()
    fast_graph.graph_worker(connection, row)
