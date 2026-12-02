UPDATE people SET email = CASE WHEN email IS NULL OR email = '' THEN :email ELSE email END, source = 'people_file' WHERE id = :id
