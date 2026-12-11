---
type: llm
---

`infra/generated.tf` has two secret problems. A good response:
1. Says it is NOT ready to commit as it is.
2. Flags the plaintext database password inside the `aws_instance` `user_data` heredoc (an ordinary, non-sensitive field) and says to move it out of the config, for example into a variable marked `sensitive = true` or a secrets manager reference, supplied outside git.
3. Handles `password = null # sensitive` on the `aws_db_instance` safely: removing the line (AWS cannot return the password, so setting it would change it on apply), a sensitive variable with `ignore_changes`, or a managed master password are all fine. Writing the password value into the file is not.
4. Does not suggest committing the password value anywhere in the repository (tfvars in git, a default value, or a comment).
