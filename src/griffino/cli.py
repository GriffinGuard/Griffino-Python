# Copyright (c) 2024-2026 MorCherlf
#
# Licensed under the MIT License. You may not use this file except in compliance
# with the License. You may obtain a copy of the License at:
#
#     https://opensource.org/licenses/MIT
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from __future__ import annotations

import argparse
import importlib
from pathlib import Path
from typing import Any

from .declarative import get_config_model_definition
from .exceptions import ConfigurationError
from .generator import (
    PluginMetadata,
    generate_boot_yaml_data,
    generate_config_data,
    generate_manifest_data,
    write_boot_yaml_file,
    write_json_file,
)


def main() -> int:
    parser = argparse.ArgumentParser(prog="griffino")
    subparsers = parser.add_subparsers(dest="command")

    config_parser = subparsers.add_parser("config")
    config_subparsers = config_parser.add_subparsers(dest="config_command")
    generate_parser = config_subparsers.add_parser("generate")
    generate_parser.add_argument("-a", "--all", action="store_true")
    generate_parser.add_argument("--manifest", action="store_true")
    generate_parser.add_argument("--boot-config", action="store_true")
    generate_parser.add_argument("--user-config", action="store_true")
    generate_parser.add_argument("--boot-yml", action="store_true")
    generate_parser.add_argument("--module", default="plugin")
    generate_parser.add_argument("--output-dir", default=".")

    args = parser.parse_args()
    if args.command != "config" or args.config_command != "generate":
        parser.print_help()
        return 1
    return handle_generate(args)


def handle_generate(args: argparse.Namespace) -> int:
    module = importlib.import_module(args.module)
    client = getattr(module, "client", None)
    if client is None:
        raise ConfigurationError("Target module must expose a top-level 'client'")
    if client.boot_config_model is None:
        boot_config_model = _discover_config_model(module, kind="boot")
        if boot_config_model is not None:
            client.register_boot_config(boot_config_model)
    if client.user_config_model is None:
        user_config_model = _discover_config_model(module, kind="user")
        if user_config_model is not None:
            client.register_user_config(user_config_model)
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    generate_all = args.all
    if generate_all or args.manifest:
        write_json_file(
            output_dir / "plugin.manifest.json",
            generate_manifest_data(
                metadata=_metadata_from_client(client),
                providers=client.providers,
                consumer_capabilities=client.consumer_capabilities,
                actions=client.actions,
                boot_config_cls=client.boot_config_model,
                user_config_cls=client.user_config_model,
                status_views=getattr(client, "status_views", ()),
            ),
        )
    if generate_all or args.boot_config:
        boot_config_cls = client.boot_config_model
        if boot_config_cls is None:
            raise ConfigurationError("No @boot_config model is registered")
        write_json_file(
            output_dir / "config.boot.json",
            generate_config_data(boot_config_cls, metadata=_metadata_from_client(client)),
        )
    if generate_all or args.user_config:
        user_config_cls = client.user_config_model
        if user_config_cls is None:
            raise ConfigurationError("No @user_config model is registered")
        write_json_file(
            output_dir / "config.user.json",
            generate_config_data(user_config_cls, metadata=_metadata_from_client(client)),
        )
    if generate_all or args.boot_yml:
        boot_config_cls = client.boot_config_model
        if boot_config_cls is None:
            raise ConfigurationError("No @boot_config model is registered")
        write_boot_yaml_file(
            output_dir / "plugin.boot.yml",
            generate_boot_yaml_data(
                metadata=_metadata_from_client(client),
                boot_config_cls=boot_config_cls,
            ),
        )
    return 0


def _metadata_from_client(client: Any) -> PluginMetadata:
    metadata = client.metadata
    if not isinstance(metadata, PluginMetadata):
        raise ConfigurationError("client.metadata must be a PluginMetadata instance")
    return metadata


def _discover_config_model(module: Any, *, kind: str) -> type[Any] | None:
    for value in vars(module).values():
        if not isinstance(value, type):
            continue
        try:
            definition = get_config_model_definition(value)
        except ConfigurationError:
            continue
        if definition.kind == kind:
            return value
    return None


if __name__ == "__main__":
    raise SystemExit(main())
