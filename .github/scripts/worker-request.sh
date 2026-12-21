# shellcheck shell=bash
# Sourced by the steps of analyze.yml (docs/design.md 4.5 and 4.6).
#
# request_worker <path> <JSON body> <file for the answer>
#
# Asks the issuer for an identity just before the request, because one lives only
# a few minutes and the analysis takes longer. Leaves the HTTP status in
# WORKER_STATUS. The answer goes to the file and is never printed: it may hold
# what the Worker holds, and the log is public. Neither the identity nor the
# answer is shown, whatever fails, and nothing is repeated or followed.

request_worker() {
  local path=$1 body=$2 answer=$3 identity

  if ! identity=$(
    curl --silent --show-error --max-time 60 \
      --header "Authorization: Bearer ${ACTIONS_ID_TOKEN_REQUEST_TOKEN}" \
      "${ACTIONS_ID_TOKEN_REQUEST_URL}&audience=tech-blog-wordcloud" |
      jq --exit-status --raw-output '.value' 2>/dev/null
  ); then
    echo "::error::No identity was issued for the request to ${path}"
    return 1
  fi
  echo "::add-mask::${identity}"

  echo "POST ${WORKER_URL}${path}"
  if ! WORKER_STATUS=$(
    curl --silent --show-error --max-time 60 --request POST \
      --header "Authorization: Bearer ${identity}" \
      --header 'Content-Type: application/json' \
      --data "${body}" \
      --output "${answer}" --write-out '%{http_code}' \
      "${WORKER_URL}${path}"
  ); then
    echo "::error::The request to ${path} got no answer"
    return 1
  fi
  echo "Answered with ${WORKER_STATUS}"
}
