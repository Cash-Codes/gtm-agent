from app.domain.groundedness import check_groundedness

# the eval scores groundedness with the exact gate the app runs in production.
# no separate "eval only" version that could quietly drift from the real one
# if the gate changes, the eval changes with it.
score_groundedness = check_groundedness
