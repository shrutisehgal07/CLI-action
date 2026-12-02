SELECT id, full_name, first_name, email, source FROM people WHERE lower(full_name) = lower(:name)
