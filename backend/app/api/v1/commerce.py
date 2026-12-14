from fastapi import APIRouter, Depends, HTTPException, Query, Body
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, or_, update
from typing import List, Optional
from pydantic import BaseModel
import re
import datetime
import random
import uuid
from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user

from backend.app.models.all_models import (
    Category, Product, CartItem, Order, OrderItem, OrderTracking, WalletTransaction, PaymentTransaction, User, Address
)
from backend.app.schemas.all_schemas import CartItemCreate, CartItemUpdate, OrderCreate

# Request schema for admin payment verification
class PaymentVerificationRequest(BaseModel):
    transaction_reference: str

# Request schema for admin refund recording
class RefundRequest(BaseModel):
    refund_reference: str

class AdminProductUpdate(BaseModel):
    name: Optional[str] = None
    slug: Optional[str] = None
    brand: Optional[str] = None
    category_id: Optional[int] = None
    unit: Optional[str] = None
    price: Optional[float] = None
    mrp: Optional[float] = None
    discount_percent: Optional[int] = None
    description: Optional[str] = None
    images: Optional[List[str]] = None
    sku: Optional[str] = None
    source_type: Optional[str] = None
    is_organic: Optional[bool] = None
    is_pesticide_safe: Optional[bool] = None
    is_farm_fresh: Optional[bool] = None
    farm_source_name: Optional[str] = None


class AdminProductCreate(BaseModel):
    name: str
    brand: Optional[str] = "KrishiGo Organics"
    category_id: int
    unit: Optional[str] = "1 kg"
    price: float
    mrp: float
    discount_percent: Optional[int] = 0
    description: Optional[str] = None
    images: Optional[List[str]] = None
    sku: str
    source_type: Optional[str] = "FARMER"
    stock: Optional[int] = 100
    is_organic: Optional[bool] = True
    is_pesticide_safe: Optional[bool] = True
    is_farm_fresh: Optional[bool] = True
    farm_source_name: Optional[str] = "Siliguri Organic Farm Collective"


class AdminRestockRequest(BaseModel):
    quantity: int
    reason: Optional[str] = "New stock received"


class AdminStockAdjustRequest(BaseModel):
    expected_stock: int
    new_stock: int
    reason: Optional[str] = "Stock quantity correction"


router = APIRouter(prefix="/commerce", tags=["E-Commerce Marketplace"])

@router.get("/categories")
async def get_categories(db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Category).order_by(Category.order_index))
    categories = res.scalars().all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "slug": c.slug,
            "description": c.description,
            "image_url": c.image_url,
            "order_index": c.order_index
        }
        for c in categories
    ]

@router.get("/products")
async def get_products(
    category_slug: Optional[str] = None,
    search: Optional[str] = None,
    page: int = Query(1, ge=1),
    limit: int = Query(24, ge=1, le=100),
    sort: Optional[str] = "popular", # popular, price_asc, price_desc, discount
    is_organic: Optional[bool] = None,
    db: AsyncSession = Depends(get_db)
):
    query = select(Product).where(Product.is_active == True)

    if category_slug and category_slug != "all" and category_slug != "all-categories":
        cat_res = await db.execute(select(Category).where(Category.slug == category_slug))
        cat = cat_res.scalar_one_or_none()
        if cat:
            query = query.where(Product.category_id == cat.id)

    if search:
        search_term = f"%{search.strip()}%"
        query = query.where(
            or_(
                Product.name.ilike(search_term),
                Product.brand.ilike(search_term),
                Product.description.ilike(search_term)
            )
        )

    if is_organic is not None:
        query = query.where(Product.is_organic == is_organic)

    
    if sort == "price_asc":
        query = query.order_by(Product.price.asc())

    elif sort == "price_desc":
        query = query.order_by(Product.price.desc())

    elif sort == "discount":
        query = query.order_by(Product.discount_percent.desc())

    elif sort == "popular":
        query = query.order_by(
        Product.review_count.desc(),
        Product.rating.desc()
    )

    else:
        query = query.order_by(Product.id.asc())

    # Count total
    count_res = await db.execute(select(func.count()).select_from(query.subquery()))
    total = count_res.scalar_one()

    # Paginate
    query = query.offset((page - 1) * limit).limit(limit)
    res = await db.execute(query)
    products = res.scalars().all()

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "products": [
            {
                "id": p.id,
                "name": p.name,
                "slug": p.slug,
                "brand": p.brand,
                "category_id": p.category_id,
                "unit": p.unit,
                "price": p.price,
                "mrp": p.mrp,
                "discount_percent": p.discount_percent,
                "rating": p.rating,
                "review_count": p.review_count,
                "freshness_score": p.freshness_score,
                "is_organic": p.is_organic,
                "is_pesticide_safe": p.is_pesticide_safe,
                "is_farm_fresh": p.is_farm_fresh,
                "farm_source_name": p.farm_source_name,
                "description": p.description,
                "images": p.images,
                "stock": p.stock,
                "sku": p.sku
            }
            for p in products
        ]
    }

@router.get("/products/featured")
async def get_featured_products(db: AsyncSession = Depends(get_db)):
    # Fresh Vegetables matching screenshot
    veg_cat = await db.execute(select(Category).where(Category.slug == "fresh-vegetables"))
    vc = veg_cat.scalar_one_or_none()
    veg_products = []
    if vc:
        res = await db.execute(
            select(Product)
            .where(
                Product.category_id == vc.id,
                Product.is_active == True
            )
            .limit(8)
        )
        veg_products = res.scalars().all()

    # Study Essentials matching screenshot
    study_cat = await db.execute(select(Category).where(Category.slug == "study-essentials"))
    sc = study_cat.scalar_one_or_none()
    study_products = []
    if sc:
        res = await db.execute(
            select(Product)
            .where(
                Product.category_id == sc.id,
                Product.is_active == True
            )
            .limit(6)
        )
        study_products = res.scalars().all()

    # Clothing & Fashion matching screenshot
    cloth_cat = await db.execute(select(Category).where(Category.slug == "clothing-fashion"))
    cc = cloth_cat.scalar_one_or_none()
    clothing_products = []
    if cc:
        res = await db.execute(
            select(Product)
            .where(
                Product.category_id == cc.id,
                Product.is_active == True
            )
            .limit(6)
        )
        clothing_products = res.scalars().all()

    # Pharmacy & Health matching screenshot
    pharm_cat = await db.execute(select(Category).where(Category.slug == "pharmacy-health"))
    pc = pharm_cat.scalar_one_or_none()
    pharmacy_products = []
    if pc:
        res = await db.execute(
            select(Product)
            .where(
                Product.category_id == pc.id,
                Product.is_active == True
            )
            .limit(6)
        )
        pharmacy_products = res.scalars().all()

    def map_p(p):
        return {
            "id": p.id,
            "name": p.name,
            "slug": p.slug,
            "brand": p.brand,
            "unit": p.unit,
            "price": p.price,
            "mrp": p.mrp,
            "discount_percent": p.discount_percent,
            "rating": p.rating,
            "freshness_score": p.freshness_score,
            "is_organic": p.is_organic,
            "farm_source_name": p.farm_source_name,
            "images": p.images,
            "stock": p.stock
        }

    return {
        "fresh_vegetables": [map_p(p) for p in veg_products],
        "study_essentials": [map_p(p) for p in study_products],
        "clothing_fashion": [map_p(p) for p in clothing_products],
        "pharmacy_health": [map_p(p) for p in pharmacy_products],
        "promotions": [
            {
                "id": "promo-1",
                "tag": "FLAT 50% OFF",
                "title": "Fresh Vegetables",
                "cta": "Shop Now →",
                "bg_gradient": "from-emerald-700 to-green-900",
                "image": "https://images.unsplash.com/photo-1540420773420-3366772f4999?w=400",
                "category_slug": "fresh-vegetables"
            },
            {
                "id": "promo-2",
                "tag": "Up to 40% OFF",
                "title": "Fruits & Dairy",
                "cta": "Shop Now →",
                "bg_gradient": "from-amber-600 to-yellow-800",
                "image": "https://images.unsplash.com/photo-1610832958506-aa56368176cf?w=400",
                "category_slug": "fresh-fruits"
            },
            {
                "id": "promo-3",
                "tag": "Daily Essentials",
                "title": "Lowest Prices",
                "cta": "Shop Now →",
                "bg_gradient": "from-red-600 to-rose-800",
                "image": "https://images.unsplash.com/photo-1578916171728-46686eac8d58?w=400",
                "category_slug": "grocery-staples"
            },
            {
                "id": "promo-4",
                "tag": "Study Essentials",
                "title": "For a Brighter Tomorrow",
                "cta": "Shop Now →",
                "bg_gradient": "from-blue-600 to-indigo-800",
                "image": "https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c?w=400",
                "category_slug": "study-essentials"
            },
            {
                "id": "promo-5",
                "tag": "Clothing & Fashion",
                "title": "Stylish & Affordable",
                "cta": "Shop Now →",
                "bg_gradient": "from-pink-600 to-rose-700",
                "image": "https://images.unsplash.com/photo-1521572267360-ee0c2909d518?w=400",
                "category_slug": "clothing-fashion"
            }
        ]
    }

@router.get("/products/{slug}")
async def get_product_details(slug: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Product).where(
            Product.slug == slug,
            Product.is_active == True
        )
    )
    product = res.scalar_one_or_none()
    if not product:
        # Fallback to search by id if slug is numeric
        if slug.isdigit():
            res2 = await db.execute(
                select(Product).where(
                    Product.id == int(slug),
                    Product.is_active == True
                )
            )
            product = res2.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    return {
        "id": product.id,
        "name": product.name,
        "slug": product.slug,
        "brand": product.brand,
        "unit": product.unit,
        "price": product.price,
        "mrp": product.mrp,
        "discount_percent": product.discount_percent,
        "rating": product.rating,
        "review_count": product.review_count,
        "freshness_score": product.freshness_score,
        "is_organic": product.is_organic,
        "is_pesticide_safe": product.is_pesticide_safe,
        "is_farm_fresh": product.is_farm_fresh,
        "farm_source_name": product.farm_source_name,
        "description": product.description,
        "images": product.images,
        "stock": product.stock,
        "sku": product.sku,
        "delivery_eta": "10-15 mins"
    }

# ==================== CART ENDPOINTS ====================

def calculate_delivery_fee(subtotal: float) -> float:

    subtotal = round(subtotal, 2)

    if subtotal <= 0:
        return 0.0

    if subtotal >= 199:
        return 0.0

    return 25.0


@router.get("/cart")
async def get_cart(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Get only the logged-in user's cart
    cart_res = await db.execute(
        select(CartItem, Product)
        .join(Product, CartItem.product_id == Product.id)
        .where(CartItem.user_id == current_user.id)
    )

    cart_rows = cart_res.all()

    items = []
    subtotal = 0.0

    for cart_item, product in cart_rows:

        line_total = product.price * cart_item.quantity
        subtotal += line_total

        items.append({
            "id": cart_item.id,
            "product_id": product.id,
            "product_name": product.name,
            "product_slug": product.slug,
            "price": product.price,
            "mrp": product.mrp,
            "unit": product.unit,
            "quantity": cart_item.quantity,
            "image": product.images[0] if product.images else None,
            "line_total": round(line_total, 2)
        })

    # Normalize subtotal
    subtotal = round(subtotal, 2)

    # Calculate delivery fee using shared pricing logic
    delivery_fee = calculate_delivery_fee(subtotal)

    total = round(subtotal + delivery_fee, 2)

    return {
        "items": items,
        "item_count": sum(i["quantity"] for i in items),
        "subtotal": round(subtotal, 2),
        "delivery_fee": delivery_fee,
        "total": total,
        "wallet_balance": current_user.wallet_balance
    }


@router.post("/cart")
async def add_to_cart(
    item: CartItemCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Step 1: Find the product
    product_res = await db.execute(
        select(Product).where(Product.id == item.product_id)
    )

    product = product_res.scalar_one_or_none()

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    if not product.is_active:
        raise HTTPException(
            status_code=400,
            detail="This product is currently unavailable"
        )

    # Step 2: Check whether requested quantity is available
    if item.quantity > product.stock:
        raise HTTPException(
            status_code=400,
            detail="Requested quantity exceeds available stock"
        )

    # Step 3: Check whether product already exists in this user's cart
    existing_res = await db.execute(
        select(CartItem).where(
            CartItem.user_id == current_user.id,
            CartItem.product_id == item.product_id
        )
    )

    existing_item = existing_res.scalar_one_or_none()

    if existing_item:

        new_quantity = existing_item.quantity + item.quantity

        if new_quantity > product.stock:
            raise HTTPException(
                status_code=400,
                detail="Requested quantity exceeds available stock"
            )

        existing_item.quantity = new_quantity

    else:

        new_item = CartItem(
            user_id=current_user.id,
            product_id=item.product_id,
            quantity=item.quantity
        )

        db.add(new_item)

    # Step 4: Save changes
    await db.commit()

    return {
        "message": "Product added to cart",
        "status": "success"
    }


@router.put("/cart/{item_id}")
async def update_cart_item(
    item_id: int,
    item: CartItemUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Step 1: Find cart item belonging to logged-in user
    cart_res = await db.execute(
        select(CartItem).where(
            CartItem.id == item_id,
            CartItem.user_id == current_user.id
        )
    )

    cart_item = cart_res.scalar_one_or_none()

    if not cart_item:
        raise HTTPException(
            status_code=404,
            detail="Cart item not found"
        )

    # Step 2: Find the associated product
    product_res = await db.execute(
        select(Product).where(
            Product.id == cart_item.product_id
        )
    )

    product = product_res.scalar_one_or_none()

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    if not product.is_active:
        raise HTTPException(
            status_code=400,
            detail="This product is currently unavailable"
        )

    # Step 3: Check available stock
    if item.quantity > product.stock:
        raise HTTPException(
            status_code=400,
            detail="Requested quantity exceeds available stock"
        )

    # Step 4: Update quantity
    cart_item.quantity = item.quantity

    # Step 5: Save changes
    await db.commit()

    return {
        "message": "Cart updated",
        "status": "success"
    }


@router.delete("/cart/{item_id}")
async def delete_cart_item(
    item_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Find cart item belonging to logged-in user
    cart_res = await db.execute(
        select(CartItem).where(
            CartItem.id == item_id,
            CartItem.user_id == current_user.id
        )
    )

    cart_item = cart_res.scalar_one_or_none()

    if not cart_item:
        raise HTTPException(
            status_code=404,
            detail="Cart item not found"
        )

    # Delete cart item
    await db.delete(cart_item)
    await db.commit()

    return {
        "message": "Item removed from cart",
        "status": "success"
    }


# ==================== CHECKOUT & ORDERS ====================

@router.post("/checkout")
async def checkout_order(
    req: OrderCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        # 1. Get the logged-in customer's cart
        cart_res = await db.execute(
            select(CartItem, Product)
            .join(Product, CartItem.product_id == Product.id)
            .where(CartItem.user_id == current_user.id)
        )

        cart_items = cart_res.all()

        if not cart_items:
            raise HTTPException(
                status_code=400,
                detail="Cart is empty"
            )

        # 2. Check product stock and calculate subtotal
        subtotal = 0.0

        for cart_item, product in cart_items:

            # Check whether product is active
            if not product.is_active:
                raise HTTPException(
                    status_code=400,
                    detail=f"{product.name} is currently unavailable and cannot be purchased"
                )

            if cart_item.quantity <= 0:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid quantity for {product.name}"
                )

            if product.stock < cart_item.quantity:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient stock for {product.name}. Available: {product.stock}"
                )

            subtotal += product.price * cart_item.quantity

        subtotal = round(subtotal, 2)

        # 3. Calculate delivery fee and discount
        discount = 0.0

        # Use the same delivery fee calculation as GET cart
        delivery_fee = calculate_delivery_fee(subtotal)

        amount_before_wallet = round(
            subtotal + delivery_fee - discount,
            2
        )

        # 4. Handle wallet payment
        wallet_deduction = 0.0

        if req.use_wallet:

            if current_user.wallet_balance < amount_before_wallet:
                raise HTTPException(
                    status_code=400,
                    detail="Insufficient wallet balance. Please use another payment method."
                )

            wallet_deduction = amount_before_wallet

        # 5. Calculate remaining amount
        total_amount = round(
            amount_before_wallet - wallet_deduction,
            2
        )

        # 6. Determine payment and order status
        if total_amount == 0:
            payment_status = "PAID"
            order_status = "CONFIRMED"
        else:
            payment_status = "PENDING"
            order_status = "PENDING"

        # 7. Generate unique order number
        order_num = (
            f"KG-{datetime.datetime.now().strftime('%Y%m%d')}-"
            f"{uuid.uuid4().hex[:8].upper()}"
        )

        # 8. Create order
        order = Order(
            order_number=order_num,
            user_id=current_user.id,
            status=order_status,
            subtotal=subtotal,
            discount=discount,
            delivery_fee=delivery_fee,
            wallet_deduction=wallet_deduction,
            total_amount=total_amount,
            payment_method=(
                "WALLET" if total_amount == 0 else req.payment_method
            ),
            payment_status=payment_status,
            delivery_address=req.delivery_address,
            estimated_delivery_minutes=15
        )

        db.add(order)
        await db.flush()


        # 8.1 Create payment transaction record
        if order.payment_method == "WALLET":

            payment_transaction = PaymentTransaction(
                order_id=order.id,
                user_id=current_user.id,
                payment_method="WALLET",
                amount=order.wallet_deduction,
                status="VERIFIED",
                transaction_reference=f"WALLET-{order.order_number}",
                verified_at=datetime.datetime.utcnow()
            )

        else:

            payment_transaction = PaymentTransaction(
                order_id=order.id,
                user_id=current_user.id,
                payment_method=order.payment_method,
                amount=order.total_amount,
                status="PENDING"
            )

        db.add(payment_transaction)
        await db.flush()

        # 8.2 Create the initial order tracking event
        initial_tracking = OrderTracking(
            order_id=order.id,
            status=order_status,
            message=(
                "Your order has been successfully confirmed."
                if order_status == "CONFIRMED"
                else "Your order has been placed and is awaiting payment confirmation."
            ),
            updated_by_user_id=current_user.id
        )

        db.add(initial_tracking)

        # 9. Create order items and update stock
        for cart_item, product in cart_items:

            order_item = OrderItem(
                order_id=order.id,
                product_id=product.id,
                product_name=product.name,
                price=product.price,
                quantity=cart_item.quantity,
                unit=product.unit,
                image_url=(
                    product.images[0]
                    if product.images else None
                )
            )

            db.add(order_item)

            # Atomically reduce product stock
            stock_result = await db.execute(
                update(Product)
                .where(
                    Product.id == product.id,
                    Product.is_active == True,
                    Product.stock >= cart_item.quantity
                )
                .values(
                    stock=Product.stock - cart_item.quantity
                )
                .execution_options(synchronize_session=False)
            )

            # Reject checkout if stock is no longer available
            if stock_result.rowcount != 1:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Insufficient stock or product unavailable "
                        f"for {product.name}. Please update your cart."
                    )
                )

            # Remove purchased item from cart
            await db.delete(cart_item)

        # 10. Deduct wallet balance
        if wallet_deduction > 0:

            current_user.wallet_balance -= wallet_deduction

            wallet_transaction = WalletTransaction(
                user_id=current_user.id,
                amount=-wallet_deduction,
                transaction_type="DEBIT",
                description="Payment for KrishiGo order",
                reference_id=order_num
            )

            db.add(wallet_transaction)

        # 11. Save checkout changes
        await db.commit()
        await db.refresh(order)
        await db.refresh(payment_transaction)

        return {
            "order_id": order.id,
            "order_number": order.order_number,
            "status": order.status,
            "payment_status": order.payment_status,
            "payment_method": order.payment_method,
            "payment_transaction_id": payment_transaction.id,
            "payment_transaction_status": payment_transaction.status,
            "subtotal": order.subtotal,
            "discount": order.discount,
            "delivery_fee": order.delivery_fee,
            "wallet_deduction": order.wallet_deduction,
            "total_amount": order.total_amount,
            "estimated_delivery_minutes": order.estimated_delivery_minutes,
            "message": "Order successfully created"
        }

    except Exception:
        await db.rollback()
        raise

@router.get("/orders")
async def get_orders(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Get orders belonging to the logged-in customer
    res = await db.execute(
        select(Order)
        .where(Order.user_id == current_user.id)
        .order_by(desc(Order.created_at))
        .limit(20)
    )

    orders = res.scalars().all()

    results = []

    for order in orders:

        # Get products belonging to this order
        items_res = await db.execute(
            select(OrderItem).where(
                OrderItem.order_id == order.id
            )
        )

        items = items_res.scalars().all()

        results.append({
            "id": order.id,
            "order_number": order.order_number,
            "status": order.status,
            "total_amount": order.total_amount,
            "created_at": order.created_at.strftime(
                "%d %b %Y, %I:%M %p"
            ),
            "estimated_delivery_minutes": order.estimated_delivery_minutes,
            "items": [
                {
                    "name": item.product_name,
                    "price": item.price,
                    "quantity": item.quantity,
                    "unit": item.unit,
                    "image": item.image_url
                }
                for item in items
            ]
        })

    return results


@router.get("/orders/{order_id}")
async def get_order_details(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Get the order belonging to the logged-in customer
    res = await db.execute(
        select(Order).where(
            Order.id == order_id,
            Order.user_id == current_user.id
        )
    )

    order = res.scalar_one_or_none()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    # Get products belonging to this order
    items_res = await db.execute(
        select(OrderItem).where(
            OrderItem.order_id == order.id
        )
    )

    items = items_res.scalars().all()

    return {
        "id": order.id,
        "order_number": order.order_number,
        "status": order.status,
        "total_amount": order.total_amount,
        "created_at": order.created_at.strftime(
            "%d %b %Y, %I:%M %p"
        ),
        "estimated_delivery_minutes": order.estimated_delivery_minutes,
        "items": [
            {
                "name": item.product_name,
                "price": item.price,
                "quantity": item.quantity,
                "unit": item.unit,
                "image": item.image_url
            }
            for item in items
        ]
    }


@router.get("/orders/{order_id}/tracking")
async def get_order_tracking(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # 1. Find the order belonging to the logged-in customer
    order_result = await db.execute(
        select(Order).where(
            Order.id == order_id,
            Order.user_id == current_user.id
        )
    )

    order = order_result.scalars().first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    # 2. Retrieve all tracking events for this order
    tracking_result = await db.execute(
        select(OrderTracking)
        .where(OrderTracking.order_id == order_id)
        .order_by(OrderTracking.created_at.asc())
    )

    tracking_events = tracking_result.scalars().all()

    # 3. Prepare tracking history
    tracking_history = []

    for event in tracking_events:
        tracking_history.append({
            "tracking_id": event.id,
            "status": event.status,
            "message": event.message,
            "updated_by_user_id": event.updated_by_user_id,
            "created_at": (
                event.created_at.isoformat()
                if event.created_at else None
            )
        })

    # 4. Return tracking information
    return {
        "order_id": order.id,
        "order_number": order.order_number,
        "current_status": order.status,
        "estimated_delivery_minutes": order.estimated_delivery_minutes,
        "tracking_history": tracking_history
    }


@router.patch("/orders/{order_id}/status")
async def update_order_status(
    order_id: int,
    status: str = Body(..., embed=True),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # 1. Only administrators can update order status
    if not current_user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Only administrators can update order status"
        )

    # 2. Find the order
    order_result = await db.execute(
        select(Order).where(Order.id == order_id)
    )

    order = order_result.scalars().first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    # 3. Define the permitted order status transitions
    allowed_transitions = {
        "PENDING": ["CONFIRMED"],
        "CONFIRMED": ["PREPARING"],
        "PREPARING": ["PACKED"],
        "PACKED": ["OUT_FOR_DELIVERY"],
        "OUT_FOR_DELIVERY": ["DELIVERED"]
    }

    # 4. Normalize the requested status
    new_status = status.strip().upper()

    if new_status not in [
        "PENDING",
        "CONFIRMED",
        "PREPARING",
        "PACKED",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
        "CANCELLED"
    ]:
        raise HTTPException(
            status_code=400,
            detail="Invalid order status"
        )

    # 5. Check whether the transition is allowed
    current_status = order.status

    if new_status not in allowed_transitions.get(
        current_status, []
    ):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot change order status from {current_status} to {new_status}"
        )

    # 6. Payment must be completed before confirmation
    if (
        current_status == "PENDING"
        and new_status == "CONFIRMED"
        and order.payment_status != "PAID"
    ):
        raise HTTPException(
            status_code=400,
            detail="Payment must be verified before confirming the order"
        )

    # 7. Update the order's current status
    order.status = new_status

    # 8. Create a tracking event
    status_messages = {
        "CONFIRMED": "Payment verified and order confirmed.",
        "PREPARING": "Your order is being prepared.",
        "PACKED": "Your order has been packed.",
        "OUT_FOR_DELIVERY": "Your order is out for delivery.",
        "DELIVERED": "Your order has been delivered successfully."
    }

    tracking_event = OrderTracking(
        order_id=order.id,
        status=new_status,
        message=status_messages.get(
            new_status,
            f"Order status updated to {new_status}."
        ),
        updated_by_user_id=current_user.id
    )

    db.add(tracking_event)

    # 9. Save both changes
    await db.commit()
    await db.refresh(order)

    return {
        "order_id": order.id,
        "order_number": order.order_number,
        "previous_status": current_status,
        "current_status": order.status,
        "message": "Order status updated successfully"
    }


@router.post("/orders/{order_id}/cancel")
async def cancel_order(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        # 1. Find the customer's order
        order_result = await db.execute(
            select(Order)
            .where(
                Order.id == order_id,
                Order.user_id == current_user.id
            )
            .with_for_update()
        )

        order = order_result.scalars().first()

        if not order:
            raise HTTPException(
                status_code=404,
                detail="Order not found"
            )

        # 2. Allow cancellation only before packing
        cancellable_statuses = ["PENDING", "CONFIRMED"]

        if order.status not in cancellable_statuses:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Order cannot be cancelled when its status "
                    f"is {order.status}"
                )
            )

        # Atomically claim the order for cancellation
        previous_status = order.status

        cancellation_result = await db.execute(
            update(Order)
            .where(
                Order.id == order.id,
                Order.user_id == current_user.id,
                Order.status == previous_status,
                Order.status.in_(cancellable_statuses),
                Order.payment_status == order.payment_status
            )
            .values(status="CANCELLED")
            .execution_options(synchronize_session=False)
        )

        if cancellation_result.rowcount != 1:
            raise HTTPException(
                status_code=409,
                detail="Order status has changed. Cancellation could not be completed."
            )

        await db.refresh(order)

        # 3. Get all items belonging to this order
        items_result = await db.execute(
            select(OrderItem).where(
                OrderItem.order_id == order.id
            )
        )

        order_items = items_result.scalars().all()

        if not order_items:
            raise HTTPException(
                status_code=400,
                detail="No order items found"
            )

        # 5. Restore product stock
        restored_items = []

        for item in order_items:

            product_result = await db.execute(
                select(Product)
                .where(Product.id == item.product_id)
                .with_for_update()
            )

            product = product_result.scalars().first()

            if not product:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Product ID {item.product_id} was not found. "
                        "Cancellation could not be completed."
                    )
                )

            # Atomically restore product stock
            stock_result = await db.execute(
                update(Product)
                .where(Product.id == item.product_id)
                .values(
                    stock=Product.stock + item.quantity
                )
                .execution_options(synchronize_session=False)
            )

            if stock_result.rowcount != 1:
                raise HTTPException(
                    status_code=409,
                    detail="Product stock restoration failed"
                )

            await db.refresh(product)

            restored_items.append({
                "product_id": product.id,
                "product_name": product.name,
                "restored_quantity": item.quantity,
                "updated_stock": product.stock
            })

        # 6. Refund wallet payment, if any
        refund_amount = 0.0

        if order.wallet_deduction > 0:

            refund_amount = round(
                order.wallet_deduction,
                2
            )

            current_user.wallet_balance += refund_amount

            refund_transaction = WalletTransaction(
                user_id=current_user.id,
                amount=refund_amount,
                transaction_type="REFUND",
                description="Refund for cancelled KrishiGo order",
                reference_id=f"{order.order_number}-REFUND"
            )

            db.add(refund_transaction)

            # Find the associated wallet payment transaction
            payment_result = await db.execute(
                select(PaymentTransaction).where(
                    PaymentTransaction.order_id == order.id
                )
            )

            payment_transaction = payment_result.scalar_one_or_none()

            if not payment_transaction:
                raise HTTPException(
                    status_code=409,
                    detail="Payment transaction not found"
                )

            if (
                payment_transaction.payment_method != "WALLET"
                or payment_transaction.status != "VERIFIED"
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Invalid wallet payment transaction"
                )

            # Update the payment transaction refund details
            payment_transaction.status = "REFUNDED"

            payment_transaction.refund_amount = refund_amount

            payment_transaction.refund_reference = (
                f"WALLET-REFUND-{order.order_number}"
            )

            payment_transaction.refunded_at = (
                datetime.datetime.utcnow()
            )

            # Update the order payment status
            order.payment_status = "REFUNDED"

        elif order.payment_status == "PENDING":

            # Find the associated payment transaction
            payment_result = await db.execute(
                select(PaymentTransaction).where(
                    PaymentTransaction.order_id == order.id
                )
            )

            payment_transaction = payment_result.scalar_one_or_none()

            if not payment_transaction:
                raise HTTPException(
                    status_code=409,
                    detail="Payment transaction not found"
                )

            if payment_transaction.status != "PENDING":
                raise HTTPException(
                    status_code=409,
                    detail="Inconsistent payment transaction status"
                )

            # Cancel the unpaid payment
            order.payment_status = "CANCELLED"
            payment_transaction.status = "CANCELLED"

        # 7. Order status already updated atomically

        # 8. Add cancellation tracking event
        cancellation_event = OrderTracking(
            order_id=order.id,
            status="CANCELLED",
            message=(
                "Your order has been cancelled. "
                "Product stock has been restored."
            ),
            updated_by_user_id=current_user.id
        )

        db.add(cancellation_event)

        # 9. Save all changes together
        await db.commit()
        await db.refresh(order)

        return {
            "order_id": order.id,
            "order_number": order.order_number,
            "previous_status": previous_status,
            "current_status": order.status,
            "payment_status": order.payment_status,
            "wallet_refund_amount": refund_amount,
            "restored_items": restored_items,
            "message": "Order cancelled successfully"
        }

    except Exception:
        await db.rollback()
        raise


@router.get("/wallet")
async def get_wallet(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    tx_res = await db.execute(
        select(WalletTransaction)
        .where(WalletTransaction.user_id == current_user.id)
        .order_by(desc(WalletTransaction.created_at))
        .limit(20)
    )

    transactions = tx_res.scalars().all()

    return {
        "balance": current_user.wallet_balance,
        "transactions": [
            {
                "id": t.id,
                "amount": t.amount,
                "type": t.transaction_type,
                "description": t.description,
                "reference_id": t.reference_id,
                "date": t.created_at.strftime("%d %b %Y, %I:%M %p")
            }
            for t in transactions
        ]
    }


@router.get("/orders/{order_id}/payment-status")
async def get_order_payment_status(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # 1. Find the order belonging to the logged-in customer
    order_result = await db.execute(
        select(Order).where(
            Order.id == order_id,
            Order.user_id == current_user.id
        )
    )

    order = order_result.scalar_one_or_none()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    # 2. Find the payment transaction for this order
    payment_result = await db.execute(
        select(PaymentTransaction).where(
            PaymentTransaction.order_id == order.id,
            PaymentTransaction.user_id == current_user.id
        )
    )

    payment_transaction = payment_result.scalar_one_or_none()

    if not payment_transaction:
        raise HTTPException(
            status_code=404,
            detail="Payment transaction not found"
        )

    # 3. Return payment details
    return {
        "order_id": order.id,
        "order_number": order.order_number,
        "order_status": order.status,
        "payment_status": order.payment_status,
        "payment_transaction_id": payment_transaction.id,
        "payment_method": payment_transaction.payment_method,
        "payment_amount": payment_transaction.amount,
        "payment_transaction_status": payment_transaction.status,
        "transaction_reference": payment_transaction.transaction_reference,
        "message": "Payment status retrieved successfully"
    }


@router.post("/orders/{order_id}/verify-payment")
async def verify_order_payment(
    order_id: int,
    req: PaymentVerificationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # 1. Only admins can verify payments
    if not current_user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )

    # 2. Find the order
    order_result = await db.execute(
        select(Order).where(Order.id == order_id)
    )

    order = order_result.scalar_one_or_none()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    # 3. Find the payment transaction
    payment_result = await db.execute(
        select(PaymentTransaction).where(
            PaymentTransaction.order_id == order.id
        )
    )

    payment_transaction = payment_result.scalar_one_or_none()

    if not payment_transaction:
        raise HTTPException(
            status_code=404,
            detail="Payment transaction not found"
        )

    # 4. Check whether payment is still pending
    if order.payment_status != "PENDING":
        raise HTTPException(
            status_code=400,
            detail="Order payment is not pending"
        )

    if payment_transaction.status != "PENDING":
        raise HTTPException(
            status_code=400,
            detail="Payment transaction is not pending"
        )

    # 5. Wallet payments should not be manually verified
    if payment_transaction.payment_method == "WALLET":
        raise HTTPException(
            status_code=400,
            detail="Wallet payment is already handled automatically"
        )

    # 6. Validate transaction reference
    transaction_reference = req.transaction_reference.strip()

    if not transaction_reference:
        raise HTTPException(
            status_code=400,
            detail="Transaction reference is required"
        )

    # 7. Check whether this reference was already used
    existing_reference_result = await db.execute(
        select(PaymentTransaction).where(
            PaymentTransaction.transaction_reference
            == transaction_reference
        )
    )

    existing_reference = (
        existing_reference_result.scalar_one_or_none()
    )

    if existing_reference:
        raise HTTPException(
            status_code=400,
            detail="Transaction reference already exists"
        )

    # 8. Mark payment as verified
    payment_transaction.transaction_reference = (
        transaction_reference
    )

    payment_transaction.status = "VERIFIED"
    payment_transaction.verified_by_user_id = current_user.id
    payment_transaction.verified_at = datetime.datetime.utcnow()

    # 9. Update the order
    order.payment_status = "PAID"
    order.status = "CONFIRMED"

    # 10. Add order tracking event
    tracking_event = OrderTracking(
        order_id=order.id,
        status="CONFIRMED",
        message="Payment verified. Your order is confirmed.",
        updated_by_user_id=current_user.id
    )

    db.add(tracking_event)

    # 11. Save changes
    await db.commit()

    await db.refresh(order)
    await db.refresh(payment_transaction)

    return {
        "order_id": order.id,
        "order_number": order.order_number,
        "order_status": order.status,
        "payment_status": order.payment_status,
        "payment_transaction_id": payment_transaction.id,
        "payment_transaction_status": payment_transaction.status,
        "transaction_reference": payment_transaction.transaction_reference,
        "verified_by_user_id": payment_transaction.verified_by_user_id,
        "message": "Payment verified successfully"
    }


@router.post("/orders/{order_id}/refund")
async def refund_order_payment(
    order_id: int,
    req: RefundRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # 1. Only admins can record refunds
    if not current_user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )

    # 2. Find the order
    order_result = await db.execute(
        select(Order).where(Order.id == order_id)
    )

    order = order_result.scalar_one_or_none()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    # 3. Find the payment transaction
    payment_result = await db.execute(
        select(PaymentTransaction).where(
            PaymentTransaction.order_id == order.id
        )
    )

    payment_transaction = payment_result.scalar_one_or_none()

    if not payment_transaction:
        raise HTTPException(
            status_code=404,
            detail="Payment transaction not found"
        )

    # 4. Only cancelled orders can be refunded
    if order.status != "CANCELLED":
        raise HTTPException(
            status_code=400,
            detail="Only cancelled orders can be refunded"
        )

    # 5. Wallet payments are already refunded by cancellation
    if payment_transaction.payment_method == "WALLET":
        raise HTTPException(
            status_code=400,
            detail="Wallet payment refund is handled automatically"
        )

    # 6. Payment must have been verified
    if payment_transaction.status != "VERIFIED":
        raise HTTPException(
            status_code=400,
            detail="Only verified payments can be refunded"
        )

    if order.payment_status != "PAID":
        raise HTTPException(
            status_code=400,
            detail="Order payment is not marked as paid"
        )

    # 7. Validate refund reference
    refund_reference = req.refund_reference.strip()

    if not refund_reference:
        raise HTTPException(
            status_code=400,
            detail="Refund reference is required"
        )

    # 8. Prevent duplicate refund references
    existing_refund_result = await db.execute(
        select(PaymentTransaction).where(
            PaymentTransaction.refund_reference
            == refund_reference
        )
    )

    existing_refund = (
        existing_refund_result.scalar_one_or_none()
    )

    if existing_refund:
        raise HTTPException(
            status_code=400,
            detail="Refund reference already exists"
        )

    # 9. Record the full refund
    refund_amount = payment_transaction.amount

    payment_transaction.status = "REFUNDED"
    payment_transaction.refund_reference = refund_reference
    payment_transaction.refund_amount = refund_amount
    payment_transaction.refunded_at = datetime.datetime.utcnow()

    order.payment_status = "REFUNDED"

    # 10. Add tracking event
    tracking_event = OrderTracking(
        order_id=order.id,
        status="CANCELLED",
        message="Refund has been processed for your cancelled order.",
        updated_by_user_id=current_user.id
    )

    db.add(tracking_event)

    # 11. Save changes
    await db.commit()

    await db.refresh(order)
    await db.refresh(payment_transaction)

    return {
        "order_id": order.id,
        "order_number": order.order_number,
        "order_status": order.status,
        "payment_status": order.payment_status,
        "payment_transaction_id": payment_transaction.id,
        "payment_transaction_status": payment_transaction.status,
        "refund_reference": payment_transaction.refund_reference,
        "refund_amount": payment_transaction.refund_amount,
        "message": "Refund recorded successfully"
    }


@router.get("/admin/inventory")
async def admin_inventory_overview(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # 1. Check admin permission
    if not current_user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )

    # 2. Fetch all products
    result = await db.execute(
        select(Product).order_by(Product.id)
    )

    products = result.scalars().all()

    # 3. Calculate inventory statistics
    total_products = len(products)

    out_of_stock_products = [
        product for product in products
        if product.stock <= 0
    ]

    in_stock_products = [
        product for product in products
        if product.stock > 0
    ]

    # 4. Prepare product inventory details
    inventory = []

    for product in products:
        inventory.append({
            "product_id": product.id,
            "name": product.name,
            "sku": product.sku,
            "category_id": product.category_id,
            "price": product.price,
            "mrp": product.mrp,
            "stock": product.stock,
            "stock_status": (
                "OUT_OF_STOCK"
                if product.stock <= 0
                else "IN_STOCK"
            )
        })

    # 5. Return inventory overview
    return {
        "total_products": total_products,
        "in_stock_products": len(in_stock_products),
        "out_of_stock_products": len(out_of_stock_products),
        "inventory": inventory
    }


@router.put("/admin/products/{product_id}")
async def admin_update_product(
    product_id: int,
    product_data: AdminProductUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        # 1. Check admin permission
        if not current_user.is_admin:
            raise HTTPException(
                status_code=403,
                detail="Admin access required"
            )

        # 2. Find the product
        product_result = await db.execute(
            select(Product)
            .where(Product.id == product_id)
            .with_for_update()
        )

        product = product_result.scalars().first()

        if not product:
            raise HTTPException(
                status_code=404,
                detail="Product not found"
            )

        # 3. Get only the fields supplied in the request
        update_data = product_data.dict(exclude_unset=True)

        if not update_data:
            raise HTTPException(
                status_code=400,
                detail="No product details provided for update"
            )

        # 4. Validate fields that cannot be null
        for field, value in update_data.items():
            if field != "description" and value is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"{field} cannot be null"
                )

        # 5. Validate product name
        if "name" in update_data and not update_data["name"].strip():
            raise HTTPException(
                status_code=400,
                detail="Product name cannot be empty"
            )

        # 6. Validate selling price and MRP
        new_price = update_data.get("price", product.price)
        new_mrp = update_data.get("mrp", product.mrp)

        if new_price < 0 or new_mrp < 0:
            raise HTTPException(
                status_code=400,
                detail="Price and MRP cannot be negative"
            )

        if new_mrp < new_price:
            raise HTTPException(
                status_code=400,
                detail="MRP cannot be lower than selling price"
            )

        # 7. Validate discount percentage
        if "discount_percent" in update_data:
            discount = update_data["discount_percent"]

            if discount < 0 or discount > 100:
                raise HTTPException(
                    status_code=400,
                    detail="Discount must be between 0 and 100"
                )

        # 8. Check whether the category exists
        if "category_id" in update_data:
            category_result = await db.execute(
                select(Category).where(
                    Category.id == update_data["category_id"]
                )
            )

            category = category_result.scalars().first()

            if not category:
                raise HTTPException(
                    status_code=404,
                    detail="Category not found"
                )

        # 9. Check duplicate slug
        if "slug" in update_data:
            if not update_data["slug"].strip():
                raise HTTPException(
                    status_code=400,
                    detail="Product slug cannot be empty"
                )

            slug_result = await db.execute(
                select(Product).where(
                    Product.slug == update_data["slug"],
                    Product.id != product_id
                )
            )

            if slug_result.scalars().first():
                raise HTTPException(
                    status_code=409,
                    detail="This product slug already exists"
                )

        # 10. Check duplicate SKU
        if "sku" in update_data:
            if not update_data["sku"].strip():
                raise HTTPException(
                    status_code=400,
                    detail="Product SKU cannot be empty"
                )

            sku_result = await db.execute(
                select(Product).where(
                    Product.sku == update_data["sku"],
                    Product.id != product_id
                )
            )

            if sku_result.scalars().first():
                raise HTTPException(
                    status_code=409,
                    detail="This product SKU already exists"
                )

        # 11. Update the supplied product fields
        for field, value in update_data.items():
            setattr(product, field, value)

        # 12. Save changes
        await db.commit()
        await db.refresh(product)

        return {
            "message": "Product updated successfully",
            "product": {
                "id": product.id,
                "name": product.name,
                "slug": product.slug,
                "brand": product.brand,
                "category_id": product.category_id,
                "unit": product.unit,
                "price": product.price,
                "mrp": product.mrp,
                "discount_percent": product.discount_percent,
                "description": product.description,
                "images": product.images,
                "sku": product.sku,
                "source_type": product.source_type,
                "is_organic": product.is_organic,
                "is_pesticide_safe": product.is_pesticide_safe,
                "is_farm_fresh": product.is_farm_fresh,
                "farm_source_name": product.farm_source_name
            }
        }

    except Exception:
        await db.rollback()
        raise


@router.post("/admin/products")
async def admin_create_product(
    product_data: AdminProductCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        # 1. Check admin permission
        if not current_user.is_admin:
            raise HTTPException(
                status_code=403,
                detail="Admin access required"
            )

        # 2. Validate product name
        if not product_data.name.strip():
            raise HTTPException(
                status_code=400,
                detail="Product name cannot be empty"
            )

        # 3. Validate SKU
        sku = product_data.sku.strip()

        if not sku:
            raise HTTPException(
                status_code=400,
                detail="Product SKU cannot be empty"
            )

        sku_result = await db.execute(
            select(Product).where(Product.sku == sku)
        )

        if sku_result.scalars().first():
            raise HTTPException(
                status_code=409,
                detail="This product SKU already exists"
            )

        # 4. Validate category
        category_result = await db.execute(
            select(Category).where(
                Category.id == product_data.category_id
            )
        )

        category = category_result.scalars().first()

        if not category:
            raise HTTPException(
                status_code=404,
                detail="Category not found"
            )

        # 5. Validate prices
        if product_data.price < 0 or product_data.mrp < 0:
            raise HTTPException(
                status_code=400,
                detail="Price and MRP cannot be negative"
            )

        if product_data.mrp < product_data.price:
            raise HTTPException(
                status_code=400,
                detail="MRP cannot be lower than selling price"
            )

        # 6. Validate discount
        if not 0 <= product_data.discount_percent <= 100:
            raise HTTPException(
                status_code=400,
                detail="Discount must be between 0 and 100"
            )

        # 7. Validate stock
        if product_data.stock < 0:
            raise HTTPException(
                status_code=400,
                detail="Stock cannot be negative"
            )

        # 8. Generate a unique slug from product name
        base_slug = re.sub(
            r"[^a-z0-9]+",
            "-",
            product_data.name.lower()
        ).strip("-")

        if not base_slug:
            raise HTTPException(
                status_code=400,
                detail="A valid product name is required to generate slug"
            )

        slug = base_slug
        counter = 2

        while True:
            slug_result = await db.execute(
                select(Product).where(Product.slug == slug)
            )

            if not slug_result.scalars().first():
                break

            slug = f"{base_slug}-{counter}"
            counter += 1

        # 9. Create the product
        new_product = Product(
            name=product_data.name.strip(),
            slug=slug,
            brand=product_data.brand,
            category_id=product_data.category_id,
            unit=product_data.unit,
            price=product_data.price,
            mrp=product_data.mrp,
            discount_percent=product_data.discount_percent,
            description=product_data.description,
            images=product_data.images or [],
            sku=sku,
            source_type=product_data.source_type,
            stock=product_data.stock,
            is_organic=product_data.is_organic,
            is_pesticide_safe=product_data.is_pesticide_safe,
            is_farm_fresh=product_data.is_farm_fresh,
            farm_source_name=product_data.farm_source_name
        )

        db.add(new_product)

        # 10. Save to database
        await db.commit()
        await db.refresh(new_product)

        return {
            "message": "Product created successfully",
            "product": {
                "id": new_product.id,
                "name": new_product.name,
                "slug": new_product.slug,
                "brand": new_product.brand,
                "category_id": new_product.category_id,
                "unit": new_product.unit,
                "price": new_product.price,
                "mrp": new_product.mrp,
                "discount_percent": new_product.discount_percent,
                "description": new_product.description,
                "images": new_product.images,
                "sku": new_product.sku,
                "source_type": new_product.source_type,
                "stock": new_product.stock,
                "is_organic": new_product.is_organic,
                "is_pesticide_safe": new_product.is_pesticide_safe,
                "is_farm_fresh": new_product.is_farm_fresh,
                "farm_source_name": new_product.farm_source_name
            }
        }

    except Exception:
        await db.rollback()
        raise


@router.post("/admin/products/{product_id}/restock")
async def admin_restock_product(
    product_id: int,
    request: AdminRestockRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # 1. Check admin permission
    if not current_user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )

    # 2. Validate quantity
    if request.quantity <= 0:
        raise HTTPException(
            status_code=400,
            detail="Restock quantity must be greater than zero"
        )

    # 3. Find the product
    result = await db.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one_or_none()

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    # 4. Atomically increase product stock
    try:
        stock_result = await db.execute(
            update(Product)
            .where(Product.id == product_id)
            .values(
                stock=func.coalesce(Product.stock, 0)
                + request.quantity
            )
            .returning(Product.stock)
            .execution_options(synchronize_session=False)
        )

        current_stock = stock_result.scalar_one_or_none()

        if current_stock is None:
            raise HTTPException(
                status_code=409,
                detail="Product restock failed"
            )

        previous_stock = current_stock - request.quantity

        # 5. Commit inventory changes
        await db.commit()

    except Exception:
        await db.rollback()
        raise

    # 6. Return updated stock details
    return {
        "message": "Product restocked successfully",
        "product_id": product.id,
        "product_name": product.name,
        "previous_stock": previous_stock,
        "restocked_quantity": request.quantity,
        "current_stock": current_stock,
        "reason": request.reason
    }


@router.put("/admin/products/{product_id}/adjust-stock")
async def admin_adjust_product_stock(
    product_id: int,
    request: AdminStockAdjustRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # 1. Check admin permission
    if not current_user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )

    # 2. Validate stock quantities
    if request.new_stock < 0:
        raise HTTPException(
            status_code=400,
            detail="Stock cannot be negative"
        )

    if request.expected_stock < 0:
        raise HTTPException(
            status_code=400,
            detail="Expected stock cannot be negative"
        )

    # 3. Find the product
    result = await db.execute(
        select(Product).where(
            Product.id == product_id
        )
    )

    product = result.scalar_one_or_none()

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    # 4. Atomically adjust stock
    try:
        stock_result = await db.execute(
            update(Product)
            .where(
                Product.id == product_id,
                Product.stock == request.expected_stock
            )
            .values(stock=request.new_stock)
            .returning(Product.stock)
            .execution_options(
                synchronize_session=False
            )
        )

        updated_stock = stock_result.scalar_one_or_none()

        # 5. Reject outdated stock information
        if updated_stock is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Stock has changed. "
                    "Refresh inventory and try again."
                )
            )

        previous_stock = request.expected_stock

        # 6. Save changes
        await db.commit()

    except Exception:
        await db.rollback()
        raise

    # 7. Return updated stock details
    return {
        "message": "Product stock adjusted successfully",
        "product_id": product.id,
        "product_name": product.name,
        "previous_stock": previous_stock,
        "new_stock": updated_stock,
        "difference": updated_stock - previous_stock,
        "reason": request.reason
    }


@router.get("/admin/inventory/low-stock")
async def admin_get_low_stock_products(
    threshold: int = 10,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # 1. Check admin permission
    if not current_user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )

    # 2. Validate threshold
    if threshold < 0:
        raise HTTPException(
            status_code=400,
            detail="Stock threshold cannot be negative"
        )

    # 3. Fetch products at or below the threshold
    result = await db.execute(
        select(Product)
        .where(Product.stock <= threshold)
        .order_by(Product.stock.asc())
    )

    products = result.scalars().all()

    # 4. Separate low-stock and out-of-stock products
    low_stock_products = []
    out_of_stock_products = []

    for product in products:
        product_data = {
            "product_id": product.id,
            "product_name": product.name,
            "sku": product.sku,
            "current_stock": product.stock,
            "threshold": threshold
        }

        if product.stock == 0:
            out_of_stock_products.append(product_data)
        else:
            low_stock_products.append(product_data)

    # 5. Return inventory monitoring report
    return {
        "threshold": threshold,
        "total_low_stock_products": len(low_stock_products),
        "total_out_of_stock_products": len(out_of_stock_products),
        "low_stock_products": low_stock_products,
        "out_of_stock_products": out_of_stock_products
    }


@router.patch("/admin/products/{product_id}/deactivate")
async def admin_deactivate_product(
    product_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # 1. Check admin permission
    if not current_user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )

    # 2. Find product
    result = await db.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one_or_none()

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    # 3. Check whether already inactive
    if not product.is_active:
        raise HTTPException(
            status_code=400,
            detail="Product is already inactive"
        )

    # 4. Deactivate product
    product.is_active = False

    # 5. Save changes
    await db.commit()
    await db.refresh(product)

    return {
        "message": "Product deactivated successfully",
        "product_id": product.id,
        "product_name": product.name,
        "is_active": product.is_active
    }

@router.patch("/admin/products/{product_id}/activate")
async def admin_activate_product(
    product_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if not current_user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )

    result = await db.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one_or_none()

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    if product.is_active:
        raise HTTPException(
            status_code=400,
            detail="Product is already active"
        )

    product.is_active = True

    await db.commit()
    await db.refresh(product)

    return {
        "message": "Product reactivated successfully",
        "product_id": product.id,
        "product_name": product.name,
        "is_active": product.is_active
    }
