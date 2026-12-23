"""2024 CUMCM A, first question. Angles in radians and distances in metres."""
import json
from pathlib import Path
import numpy as np


def simulate():
    b = .55 / (2 * np.pi)
    start = 32 * np.pi
    t = np.arange(301)
    def arc(u):
        return b * .5 * (u * np.hypot(1, u) + np.arcsinh(u))
    target = arc(start) - t
    theta = np.sqrt(2 * target / b)
    for _ in range(6):
        theta -= (arc(theta) - target) / (b * np.hypot(1, theta))
    # Follow the local root on the outer arm. A link is a chord, not arc length.
    def point(u):
        return b*u*np.exp(1j*u)
    def tangent(u):
        return b*(1+1j*u)*np.exp(1j*u)
    points = [point(theta)]
    velocities = [-tangent(theta) / np.abs(tangent(theta))]
    for length in [2.86] + [1.65]*222:
        u = theta + length/np.abs(tangent(theta))
        for _ in range(6):
            delta = point(u)-points[-1]
            u -= (np.abs(delta)**2-length**2) / (2*(np.conj(delta)*tangent(u)).real)
        if not np.all((u > theta) & (u-theta < np.pi)):
            raise ValueError("solver left the local spiral arm")
        theta = u
        segment = point(u) - points[-1]
        # Differentiate the fixed-distance constraint to obtain the next speed.
        rate = (np.conj(segment)*velocities[-1]).real / (np.conj(segment)*tangent(u)).real
        points.append(point(u))
        velocities.append(rate*tangent(u))
    return np.asarray(points), np.asarray(velocities)


if __name__ == "__main__":
    from openpyxl import Workbook
    positions, velocities = simulate()
    out = Path("results")
    out.mkdir(exist_ok=True)
    np.savez(out/"dragon.npz", positions=positions, velocities=velocities)
    book = Workbook(write_only=True)
    for label, fields in (("位置", (("x",positions.real),("y",positions.imag))),
                          ("速度", (("speed",abs(velocities)),))):
        sheet = book.create_sheet(label)
        sheet.append(["把手"] + [f"{i} s" for i in range(301)])
        for i in range(len(positions)):
            for axis, data in fields:
                sheet.append([f"{i} {axis}"]+data[i].round(6).tolist())
    book.save(out/"result1.xlsx")
    print(json.dumps({"handles":len(positions),"times":positions.shape[1]}))
