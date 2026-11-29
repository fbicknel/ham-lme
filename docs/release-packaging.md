# Release packaging

The release workflow tests and builds distributions on relevant pull requests. A pushed version tag additionally verifies that the tag equals `v` plus the package version in pyproject.toml, then attaches the wheel, source distribution and SHA256SUMS to the GitHub release. A missing release is created as a draft for owner review. Existing assets are not overwritten. Review the release and publish it explicitly when acceptance is complete. The workflow does not publish to PyPI.

Before tagging, merge a version bump through a pull request and complete release acceptance. Verify downloaded assets with `sha256sum -c SHA256SUMS` in the directory containing the distributions. Checksums detect corruption but do not independently authenticate the publisher.

The future installer will consume published stable release assets and delegate application-specific initialization to the setup command. It will not expose examination class or pool arguments.
