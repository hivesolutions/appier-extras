# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

*

### Changed

* Python 3.15 in the continuous integration pipeline
* Releases built on Python 3.15
* Line endings of the files normalized to LF

### Fixed

*

## [0.27.3] - 2026-12-08

### Fixed

* Social login pages failing with a server error instead of not found when their provider is not set up
* Permission check when linking and unlinking the global social accounts
* Unlinking GitHub from an account clearing its Twitter link instead
* Unlinking a social account without being signed in failing with a server error
* Unlinking Facebook not keeping its redirect within the app
* Malformed social sign in callbacks failing with a server error

## [0.27.2] - 2026-12-08

### Fixed

* Database queries and outbound calls made outside a request or job starting Sentry traces of their own - [#50](https://github.com/hivesolutions/appier-extras/issues/50)

## [0.27.1] - 2026-12-07

### Fixed

* Traces sent to Sentry without their environment and release - [#50](https://github.com/hivesolutions/appier-extras/issues/50)

## [0.27.0] - 2026-12-07

### Added

* Sentry errors, traces and logs, enabled by setting the Sentry DSN, with cookies, credentials, request bodies and IP addresses filtered out - [#50](https://github.com/hivesolutions/appier-extras/issues/50)

## [0.26.8] - 2026-04-29

### Changed

* Parametrized link forms in entity, model, and view show templates now submit with `target="_blank"` and `class="no-async"`, opening the response in a new tab consistently with the parameter-less link buttons

## [0.26.7] - 2026-04-28

### Changed

* Index (`index="all"`) added to `key`, `reset_token`, and `confirmation_token` fields of the `Account` model

## [0.26.6] - 2025-09-15

### Added

* Improved default handling

## [0.26.5] - 2025-09-12

### Added

* Support for automated decoding of CSV files

## [0.26.4] - 2025-09-12

### Added

* Support for continuos paging for non pageable models

## [0.26.3] - 2025-06-03

### Fixed

* The `owner` parameter

## [0.26.2] - 2025-06-03

### Fixed

* Relative URL fix when using a `next` param
* Dynamic FIDO Name and ID generation

## [0.26.1] - 2024-06-03

### Added

* Cron Jobs (Tasks) listing support

## [0.26.0] - 2024-05-22

### Added

* Support for FIDO2 and OTP for 2FA authentication - [#45](https://github.com/hivesolutions/appier-extras/issues/45)

## [0.25.1] - 2024-02-02

### Fixed

* Issue with `image_resize()` method - [#42](https://github.com/hivesolutions/appier-extras/issues/42)

## [0.25.0] - 2024-01-04

### Changed

* Renamed repository to `appier-extras`
* New year naming 2023
* Changed codebase to make it compliant with Black code formatter

### Fixed

* Issue with Pillow and the ANTIALIAS resampling constant

## [0.24.9] - 2022-10-22

### Fixed

* More flexible support for multiple recaptcha tokens

## [0.24.8] - 2022-08-02

### Fixed

* Removed nightly build from `.travis.yml`
* Recover password with link to return to the previous page instead of the sign in page

## [0.24.7] - 2022-05-02

### Added

* Lazy loading of image data

## [0.24.6] - 2022-05-02

### Added

* Support for resizing in the avatar routes

## [0.24.5] - 2021-12-26

### Added

* More debug information to logstash and loggly parts

## [0.24.4] - 2021-07-23

### Added

* Support for multiple child add and remove at the `Role` entity level

## [0.24.3] - 2021-07-01

### Fixed

* Issue related with bad list merging in `_join_m`

## [0.24.2] - 2021-06-28

### Added

* RIPE Compose library version loader

## [0.24.1] - 2021-05-22

### Added

* Support for `OAuthToken` patching upon change of username

## [0.24.0] - 2021-05-21

### Added

* Account impersonation support

## [0.23.9] - 2021-05-18

### Added

* Support for changing email of an account

## [0.23.8] - 2021-05-18

### Added

* Support for changing username of an account

## [0.23.7] - 2021-04-08

### Added

* More API endpoints

## [0.23.6] - 2021-03-23

### Added

* `get/find/count/paginate_ve` methods in `Base` model entity

## [0.23.5] - 2021-03-23

### Added

* Support for secrets in `Base` model entity
