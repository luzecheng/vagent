"""Read a frame range of the original studio choreography with registered assets."""
from film_stage import pose as source_pose


def pose(ctx, spec, f):
    source_pose(ctx,(f+spec['start'])/30)
    return {}
