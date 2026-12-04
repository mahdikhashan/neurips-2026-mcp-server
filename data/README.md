# Data

Version v0.1.0. 9,094 papers, 882 questions, 300 answers. JSON Lines: one object per line.

All text fields were written by language models from the title and abstract of each paper (see the front page for which). Titles and abstracts are not included: use `neurips_url`.
The answers' quoted abstract sentences were removed for the same reason. No licence has been set yet: ask before reusing the files.

## questions.jsonl
`id`, `question`, `label` (short title), `category_id`, `category`, `group_id`, `group`, `n_papers`, `rank` (1 = most papers), `answered`, `status` (verified, partially_verified, no_consensus), `bottom_line`, `approaches`, `paper_ids`, `map_x`, `map_y`.

## answers.jsonl
`question_id`, `status`, `answer`: `bottom_line`, `convergence` (claims with the papers that support them), `contested`, `isolated`, `gaps`, `off_topic`, `not_placed`, `verification` (counts and a log of what the two checking models changed or disputed). Papers are cited by id.

## papers.jsonl
`id` (`p` plus the NeurIPS poster number), `title`, `authors`, `neurips_url`, `openreview_id`, `alphaxiv_url`, `category_id`, `category`, `group_id`, `group`, `map_x`, `map_y`, `paper_type`, `keywords`, the model-written fields
(summary, explain_to_a_5_year_old, explain_to_a_5_year_old_longer, explain_to_a_technical_audience, problem_statement, methodology, results, contributions, limitations_assumptions, practical_relevance) and `question_ids` (the questions the paper is counted under; empty when it asks no question that three or more papers share).

## areas.json
Present when the site has areas: `slug`, `name`, `parent` (the part of the field it belongs to), `n_papers`, `how_picked` and `sub_categories`: `id`, `name`, `description` and `groups` (`id`, `name`, `description`, `paper_ids`).
An area with one sub-category has the name of the area for it. A paper can be in several areas.

## hierarchy.json
`question_categories`, `question_groups`, `paper_categories` and `paper_groups`: id, name, description and parent.
