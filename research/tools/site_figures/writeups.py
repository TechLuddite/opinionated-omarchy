"""Figures for writeups/2026-09-01-merge-gapfill-silent-defects.md (writeups.html).

writeups-defect-path   how the two defects in merge_gapfill.py combined. A diagram of the
                       code path the post-mortem describes. It draws no numbers.
"""
from site_figures import register
from site_figures import svg
from site_figures.corpus import check_boxes
from site_figures.svg import Arrow, Box

@register("writeups-defect-path")
def fig_defect_path(ctx):
    boxes = [
        Box("verdict", 0, 0, 162, 58, ["auditor verdict", "corrected_cause"]),
        Box("apply", 178, 0, 162, 58, ["defect 2", "apply_verdict()", "sets no stamp"]),
        Box("write", 178, 86, 162, 58, ["defect 1", "the writer's FIELDS", "drops the stamp"]),
        Box("jsonl", 0, 86, 162, 58, ["problems.jsonl", "no stamp on", "any record"]),
        Box("render", 0, 172, 162, 58, ["renderers", "build_db.py, ask.py"]),
        Box("page", 178, 172, 162, 58, ["published note", "cause not rewritten",
                                        "which is false"]),
    ]
    check_boxes(boxes)
    arrows = [Arrow("verdict", "apply"), Arrow("apply", "write"), Arrow("write", "jsonl"),
              Arrow("jsonl", "render"), Arrow("render", "page")]
    chart = svg.diagram(ctx.name, boxes, arrows,
                        "The path by which the two defects would have combined", height=230)
    cap = ("Defect 2 rewrites a cause without setting `cause_reconciled`, and defect 1 drops the "
           "field from every record on write, including stamps set in earlier sessions. Both "
           "renderers branch on that field, so every rewritten cause would have been published "
           "with a disclaimer saying it was never rewritten. Neither defect ever ran on the "
           "real corpus.")
    return svg.figure(ctx.name, "Why the two defects compound", chart, cap)
