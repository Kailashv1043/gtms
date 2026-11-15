import enum
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Date, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from gtms.db import Base, SoftDelete, Timestamps, UUIDPk, enum_column, fk
from gtms.money import QUANTITY


class ShipmentKind(enum.StrEnum):
    DOMESTIC_DISPATCH = "domestic_dispatch"  # to an Indian exporter's warehouse or port
    EXPORT = "export"


class TransportMode(enum.StrEnum):
    ROAD = "road"
    RAIL = "rail"
    SEA = "sea"
    AIR = "air"
    COURIER = "courier"


class ShipmentStatus(enum.StrEnum):
    PLANNED = "planned"
    BOOKED = "booked"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class Shipment(UUIDPk, Timestamps, SoftDelete, Base):
    """A sales order can ship in several consignments, and one consignment can
    consolidate several purchase orders (blueprint §3.8)."""

    __tablename__ = "shipments"

    shipment_number: Mapped[str] = mapped_column(String(30), unique=True)
    sales_order_id: Mapped[uuid.UUID] = fk("sales_orders.id")
    kind: Mapped[ShipmentKind] = enum_column(ShipmentKind)
    mode: Mapped[TransportMode] = enum_column(TransportMode)
    forwarder: Mapped[str | None] = mapped_column(String(160))
    carrier: Mapped[str | None] = mapped_column(String(160))
    booking_number: Mapped[str | None] = mapped_column(String(60))
    container_number: Mapped[str | None] = mapped_column(String(20))
    vehicle_number: Mapped[str | None] = mapped_column(String(20))
    origin: Mapped[str | None] = mapped_column(String(160))
    destination: Mapped[str | None] = mapped_column(String(160))
    etd: Mapped[date | None] = mapped_column(Date, index=True)
    atd: Mapped[date | None] = mapped_column(Date)
    eta: Mapped[date | None] = mapped_column(Date, index=True)
    ata: Mapped[date | None] = mapped_column(Date)
    # Bill of lading, air waybill or lorry receipt number.
    transport_document_number: Mapped[str | None] = mapped_column(String(60))
    tracking_reference: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[ShipmentStatus] = enum_column(
        ShipmentStatus, default=ShipmentStatus.PLANNED, index=True
    )
    delivery_confirmed_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)


class ShipmentPurchaseOrder(Base):
    __tablename__ = "shipment_purchase_orders"

    shipment_id: Mapped[uuid.UUID] = fk("shipments.id", ondelete="CASCADE", primary_key=True)
    purchase_order_id: Mapped[uuid.UUID] = fk(
        "purchase_orders.id", ondelete="RESTRICT", primary_key=True
    )


class ShipmentItem(UUIDPk, Base):
    """Quantity actually shipped per order line, so split and partial shipments
    report correctly (blueprint §5, recommended addition)."""

    __tablename__ = "shipment_items"

    shipment_id: Mapped[uuid.UUID] = fk("shipments.id", ondelete="CASCADE")
    sales_order_item_id: Mapped[uuid.UUID] = fk("sales_order_items.id")
    purchase_order_item_id: Mapped[uuid.UUID | None] = fk("purchase_order_items.id")
    quantity: Mapped[Decimal] = mapped_column(QUANTITY)
