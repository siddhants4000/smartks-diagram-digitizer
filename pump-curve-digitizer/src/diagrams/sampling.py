"""Sampling and interpolation shared across component types."""
import numpy as np

# Input: requested sample count. Output: no value; raises an error unless it is an integer from
# 2 to 1000. This prevents an invalid or excessive point count for the UI.
def validate_count(count):
    """At least two samples are needed to include both endpoints."""
    if not isinstance(count, int) or not 2 <= count <= 1000:
        raise ValueError('Select an integer point count from 2 to 1000.')



def sample_linear(x,y,count,lower=None):
    """Return exactly count equally spaced x values and interpolated y values.

    Optional lower bound restricts the sampling domain (e.g. non-negative
    pump flow). Never extrapolate beyond original source vertices.
    """
    validate_count(count)
    x,y=np.asarray(x,dtype=float),np.asarray(y,dtype=float)
    if len(x)<2 or x.shape!=y.shape or not np.isfinite(x).all() or not np.isfinite(y).all() or not np.all(np.diff(x)>0):
        raise ValueError('Sampling requires finite, strictly increasing x values.')
    lo=x[0] if lower is None else max(lower,x[0])
    if x[-1]<=lo: raise ValueError('No interval to sample.')
    # KEY SAMPLING: linspace sets resolution; interp estimates between vertices.
    grid=np.linspace(lo,x[-1],count)
    return grid,np.interp(grid,x,y)


def sample_plot(points,x_cal,y_cal,count):
    """Sample uniformly in plotted x, then convert both axes to physical values.

    This preserves straight PDF segments even on logarithmic axes. Log x
    yields geometric spacing in engineering x, not equally spaced values.
    Returns engineering x/y and their corresponding PDF coordinates.
    """
    from .axes import convert
    points=np.asarray(points,dtype=float)
    px,py=sample_linear(points[:,0],points[:,1],count)
    return convert(px,x_cal),convert(py,y_cal),px,py
