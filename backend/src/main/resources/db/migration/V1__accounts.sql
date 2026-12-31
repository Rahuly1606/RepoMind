CREATE TABLE account (
    owner_id varchar(32) PRIMARY KEY,
    display_name varchar(80) NOT NULL,
    enabled boolean NOT NULL,
    session_epoch bigint NOT NULL,
    last_login bigint NOT NULL,
    version bigint NOT NULL
);
CREATE TABLE external_identity (
    provider varchar(20) NOT NULL,
    subject_id varchar(24) NOT NULL,
    owner_id varchar(32) NOT NULL UNIQUE REFERENCES account(owner_id) ON DELETE CASCADE,
    PRIMARY KEY(provider, subject_id)
);
