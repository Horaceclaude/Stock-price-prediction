#!/bin/sh
# The last step of every build of the website: take the news the live job has collected (branch "live": headlines.json by engine/headlines.py,
# news/ by engine/newsfeed.py) and work out the quick-trade scores, then every number of them a second time (scripts/check_quick.py: a wrong one is not published). The pages read the news lists straight from that branch, so they are not
# copied into the website a second time. Then the numbers behind the predicted
# next closing prices (scripts/tomorrow.js) and the other names people type in the search (scripts/search_names.py).   sh scripts/score_and_news.sh build/data
data=$1; tmp=$(mktemp -d)
if git fetch -q --depth 1 origin live; then
  { git show FETCH_HEAD:headlines.json > "$tmp/h" && mv "$tmp/h" "$data/headlines.json"; } || echo "no newer list of analysts' actions and bad news: the pages show its age"
  { git archive FETCH_HEAD news > "$tmp/news.tar" && tar -x -C "$tmp" -f "$tmp/news.tar"; } || echo "no news lists yet: headlines count as neutral"
else
  echo "the branch live could not be read: the news of the last build is used, and the pages show its age"
fi
node "$(dirname "$0")/quick_grades.js" "$data" "$tmp" || echo "quick-trade scores failed (the site works without them)"
python3 "$(dirname "$0")/check_quick.py" "$data" || echo "the second calculation of the scores did not run: the pages say so"
node "$(dirname "$0")/tomorrow.js" build "$data" || echo "the predicted next closing prices failed (the site works without them)"
python3 "$(dirname "$0")/check_tomorrow.py" "$data" || echo "the second calculation of the predicted prices did not run"
python3 "$(dirname "$0")/search_names.py" "$data" || echo "other names for the search failed (it still knows codes and official names)"
rm -rf "$tmp"
