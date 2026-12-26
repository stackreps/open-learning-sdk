# Repository Development Guidelines

This is a public repository maintained by Stackreps GmbH.

All contributions must be suitable for unrestricted public disclosure.

## Mandatory development boundaries

- Maintain an independent implementation.
- Use only publicly available concepts and information.
- Never import or copy proprietary application code.
- Never access private company systems for development.
- Never include credentials or internal configurations.
- Never introduce private service dependencies.
- Never expose confidential business information.
- Never include real customer or production data.
- Use synthetic examples and test fixtures exclusively.
- Keep the SDK independent and offline-capable.
- Review all changes for accidental information disclosure.
- Treat documentation, comments and Git metadata as public.
- Report sensitive findings privately to the maintainers.
- Exclude any information whose publication is uncertain.

## Architectural scope

This repository provides generic educational algorithms and reusable learning
utilities.

It must remain independent from commercial applications.

Changes that expand the publication scope require explicit maintainer approval.

## Before every commit

- Review every staged file.
- Review the complete staged diff.
- Check for credentials and confidential information.
- Check for unintended files and metadata.
- Run automated tests.
- Confirm documentation accurately represents functionality.
- Do not publish changes when confidentiality is uncertain.
