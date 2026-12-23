import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from orders.models import Category, DeliveryArea, Flavor, Product, StoreSetting


class Command(BaseCommand):
    help = "Popula o banco com cardápio, sabores, áreas de entrega e configurações da loja."

    def add_arguments(self, parser):
        parser.add_argument(
            "--store-fixture",
            choices=("staging", "production"),
            default="staging",
            help="Selecione staging (padrao) ou production (fixture local privado).",
        )

    def handle(self, *args, **options):
        fixture_dir = Path(__file__).resolve().parents[2] / "fixtures"
        menu_data = json.loads((fixture_dir / "menu.json").read_text(encoding="utf-8"))
        store_fixture = self.store_fixture_path(options["store_fixture"])
        if not store_fixture.is_file():
            raise CommandError(
                f"Fixture da loja '{options['store_fixture']}' nao encontrado. "
                "O fixture production e mantido apenas localmente."
            )
        store_data = json.loads(store_fixture.read_text(encoding="utf-8"))

        self.seed_store(store_data)
        self.seed_delivery_areas(store_data)
        self.seed_menu(menu_data)
        self.seed_flavors(menu_data)

        self.stdout.write(self.style.SUCCESS("Dados iniciais carregados com sucesso."))

    @staticmethod
    def store_fixture_path(selection):
        if selection not in {"staging", "production"}:
            raise ValueError("store-fixture deve ser 'staging' ou 'production'.")
        fixture_dir = Path(__file__).resolve().parents[2] / "fixtures"
        filename = "store.staging.json" if selection == "staging" else "store.json"
        return fixture_dir / filename

    def seed_store(self, store_data):
        config = store_data["storeConfig"]
        StoreSetting.objects.update_or_create(
            id=1,
            defaults={
                "whatsapp_number": config["whatsappNumber"],
                "pix_key": config["pixKey"],
                "pix_receiver": config["pixReceiver"],
                "pix_city": config["pixCity"],
                "schedule": config["schedule"],
            },
        )

    def seed_delivery_areas(self, store_data):
        for index, area in enumerate(store_data["locaisEntrega"]):
            DeliveryArea.objects.update_or_create(
                value=area["value"],
                defaults={
                    "label": area["label"],
                    "fee": area["taxa"],
                    "sort_order": index,
                    "is_active": True,
                },
            )

    def seed_menu(self, menu_data):
        for category_index, section in enumerate(menu_data["cardapio"]):
            category, _ = Category.objects.update_or_create(
                name=section["categoria"],
                defaults={
                    "is_featured": section.get("destaque", False),
                    "sort_order": category_index,
                },
            )

            for product_index, product in enumerate(section["produtos"]):
                Product.objects.update_or_create(
                    category=category,
                    legacy_id=product["id"],
                    defaults={
                        "name": product["nome"],
                        "description": product["descricao"],
                        "price": product["preco"],
                        "requires_flavors": product.get("requiresFlavors", False),
                        "requires_large_flavor_mix": product.get("requiresLargeFlavorMix", False),
                        "requires_combo_flavors": product.get("requiresComboFlavors", False),
                        "flavor_count": product.get("flavorCount", 0),
                        "sort_order": product_index,
                        "is_active": True,
                    },
                )

    def seed_flavors(self, menu_data):
        for index, name in enumerate(menu_data["saboresPizzaFamilia"]):
            Flavor.objects.update_or_create(
                name=name,
                type=Flavor.FAMILY,
                defaults={"sort_order": index, "price": None},
            )

        for index, name in enumerate(menu_data["saboresCombosPizza"]):
            Flavor.objects.update_or_create(
                name=name,
                type=Flavor.COMBO,
                defaults={"sort_order": index, "price": None},
            )

        for index, flavor in enumerate(menu_data["saboresPizzaGrande"]):
            Flavor.objects.update_or_create(
                name=flavor["nome"],
                type=Flavor.LARGE,
                defaults={"sort_order": index, "price": flavor["preco"]},
            )
