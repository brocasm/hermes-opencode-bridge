# Resolve the DESCENDANT closure of one root session (root itself excluded).
#
# Why: an ask-user form lives on the SUBAGENT session that asked it — the parent's /form is empty
# while its TUI shows a question. A pilot must therefore sweep its own project's tree, and only that
# tree: several projects can run in parallel against the same OpenCode service and answering another
# project's gate is a real hazard.
#
# input : the GET /api/session payload: {"data": [{"id","parentID","time":{"updated"}}, ...]}
# args  : --arg root <ses_id> --argjson now <ms> --argjson max_age_ms <ms>
# output: one line per descendant: "<session_id>\t<age_minutes>"
. as $doc
| $doc.data as $all
| ([$all[] | select(.id == $root)]) as $rootnode
| (reduce range(0; 12) as $i ({seen: $rootnode, frontier: $rootnode};
     .frontier as $f
     | ($all | map(select(.parentID as $p | ($f | map(.id) | index($p))))) as $kids
     | {seen: (.seen + $kids), frontier: $kids})
  ) | .seen
| unique_by(.id)
| map(select(.id != $root))
| map(select((($now - (.time.updated // $now)) <= $max_age_ms)))
| .[]
| "\(.id)\t\(((($now - (.time.updated // $now)) / 60000) | floor))"
