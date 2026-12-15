# Contributing

Use a branch per change. Install requirements-dev.txt in a virtual environment and follow the [verification guide](docs/release.md). Keep generated datasets, model candidates, private records and credentials outside Git. Test with synthetic records and the sandbox. Reproduce failures before changing behavior. Include the version, test command and result in the pull request.

For model changes, preserve the held-out split. Report both missed labels and false detections. Keep the previous checkpoint available for rollback.

Use semantic versions. Increment the patch number for a compatible fix, the minor number for a new compatible feature, and the major number for an incompatible interface. Update VERSION and the release notes together.
