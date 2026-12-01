# PROMPT.md

Prompts used with `google/gemma-3-1b-it` to identify key data elements (KDEs).
Each CIS document is split into chunks of 10 recommendations. `{requirements}` is replaced by one chunk, one `<id>: <title>` line per recommendation, e.g.:

```text
4.1: Ensure that a user for the container has been created
4.2: Ensure that containers use only trusted base images
```

## zero-shot

```text
You are a security requirements analyst.
Identify the key data elements (KDEs) in the security requirements below. A key data element is the specific configuration item, file, setting, resource or artifact that a requirement constrains (for example a user account, a file permission, a network port, a daemon flag). One key data element may map to multiple requirements.

Output format (YAML list, nothing else):
- name: <short key data element name>
  requirements: [<requirement id>, <requirement id>]

Requirements:
{requirements}

Key data elements:
```

## few-shot

```text
You are a security requirements analyst.
Identify the key data elements (KDEs) in security requirements. A key data element is the configuration item, file, setting, resource or artifact that a requirement constrains. One key data element may map to multiple requirements. Follow the examples exactly.

Example 1
Requirements:
9.1: Ensure that the web server configuration file ownership is set to root:root
9.2: Ensure that the web server configuration file permissions are set to 644
9.3: Ensure TLS 1.2 or higher is enabled on the web server listener

Key data elements:
- name: web server configuration file
  requirements: [9.1, 9.2]
- name: tls version
  requirements: [9.3]

Example 2
Requirements:
8.4: Ensure that the database service account is not root
8.5: Ensure that the database listens only on the loopback interface
8.6: Ensure that the database port is not exposed to the public network
8.7: Ensure that a non-root user is configured for the backup job

Key data elements:
- name: service account user
  requirements: [8.4, 8.7]
- name: network listener
  requirements: [8.5, 8.6]

Now do the same for these requirements.
Requirements:
{requirements}

Key data elements:
```

## chain-of-thought

```text
You are a security requirements analyst.
Your task is to identify the key data elements (KDEs) in the security requirements below. A key data element is the configuration item, file, setting, resource or artifact that a requirement constrains. One key data element may map to multiple requirements.

Think step by step:
Step 1: For each requirement, write one line '<requirement id> -> <item it constrains>'.
Step 2: Requirements whose items are the same belong to one key data element.
Step 3: Give each key data element a short name.
Step 4: Write the line 'FINAL ANSWER:' followed by the YAML list. List under each key data element ONLY the requirement ids from Step 1 that point to it; do not copy the same ids to every element.

Output format (YAML list, nothing else):
- name: <short key data element name>
  requirements: [<requirement id>, <requirement id>]

Requirements:
{requirements}

Let's think step by step.
```
