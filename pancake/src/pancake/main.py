import random
from collections import deque
from enum import Enum

from pydantic import BaseModel, Field

rng = random.Random(42)


# ==========================================
# ENUMS
# ==========================================

class TileTerrain(Enum):
    GRASS = "grass"


class Infrastructure(Enum):
    FARM = "farm"


class Resource(Enum):
    FOOD = "food"


# ==========================================
# MODELS
# ==========================================

class Tile(BaseModel):
    terrain: TileTerrain = TileTerrain.GRASS
    infrastructure: Infrastructure | None = None 

    resource: Resource | None = None
    production_per_turn: int = 0

    def __str__(self):
        infrastructure = f'{self.infrastructure.value}' if self.infrastructure else "no infra"
        produces = f"{self.production_per_turn} {self.resource.value}" if self.resource else "nothing"

        return (
            f"Tile({self.terrain.value}, "
            f"{infrastructure}, "
            f"produces= {produces})"
        )


class Stockpile(BaseModel):
    food: int = 0

    def __str__(self):
        return f"Stockpile(food={self.food})"


class Territory(BaseModel):
    id: int
    pops: int

    tiles: list[Tile] = Field(default_factory=list)
    connections: list[int] = Field(default_factory=list)

    gold: int = 100
    stockpile: Stockpile = Field(default_factory=Stockpile)

    def __str__(self):
        return (
            f"Territory({self.id}, "
            f"pops={self.pops}, "
            f"gold={self.gold}, "
            f"{self.stockpile})"
        )


class Trade(BaseModel):
    seller_id: int
    buyer_id: int

    resource: Resource
    quantity: int

    distance: int
    transport_cost: int
    
    price_per_unit: int
    goods_cost: int
    
    total_price: int


# ==========================================
# CONSTANTS
# ==========================================

class SimulationConstants:
    TRANSPORT_COST_PER_TERRITORY = 1

    POPULATION_GROWTH_RATE = 1
    POPULATION_DECLINE_RATE = 1
    POPULATION_UPDATE_INTERVAL = 5
    
    FOOD_PER_PERSON = 2
    FOOD_RESERVE_PER_PERSON = 2
    BASE_FOOD_PRICE = 1
    MIN_FOOD_PRICE = 1
    MAX_FOOD_PRICE = 10


# ==========================================
# PRODUCTION AND CONSUMPTION
# ==========================================

def get_food_production(territory: Territory) -> int:
    return sum(
        tile.production_per_turn
        for tile in territory.tiles
        if tile.resource == Resource.FOOD
    )


def get_food_needed(territory: Territory) -> int:
    return territory.pops * SimulationConstants.FOOD_PER_PERSON


# ==========================================
# SUPPLY AND DEMAND
# ==========================================

def get_food_reserve(territory: Territory) -> int:
    return (
        territory.pops
        * SimulationConstants.FOOD_RESERVE_PER_PERSON
    )


def get_food_surplus(territory: Territory) -> int:
    protected_food = (
        get_food_needed(territory)
        + get_food_reserve(territory)
    )

    return max(
        0,
        territory.stockpile.food - protected_food,
    )


def get_food_shortage(territory: Territory) -> int:
    return max(
        0,
        get_food_needed(territory) - territory.stockpile.food,
    )


# ==========================================
# DISTANCE 
# ==========================================

def get_territory_distance(
    territories: list[Territory],
    start_id: int,
    target_id: int,
) -> int | None:
    territory_map = {t.id: t for t in territories}

    if start_id not in territory_map or target_id not in territory_map:
        return None

    queue = deque([(start_id, 0)])
    visited = {start_id}

    while queue:
        current_id, distance = queue.popleft()

        if current_id == target_id:
            return distance

        current = territory_map[current_id]

        for neighbor_id in current.connections:
            if neighbor_id not in visited and neighbor_id in territory_map:
                visited.add(neighbor_id)
                queue.append((neighbor_id, distance + 1))

    return None


# ==========================================
# TRADING
# ==========================================


def get_trade_quantity(seller: Territory, buyer: Territory) -> int:
    return min(
        get_food_surplus(seller),
        get_food_shortage(buyer),
    )

def get_delivered_food_price(
    territories: list[Territory],
    seller: Territory,
    buyer: Territory,
    market_price: int,
) -> int | None:
    distance = get_territory_distance(
        territories,
        seller.id,
        buyer.id,
    )

    if distance is None:
        return None

    transport_cost = (
        distance * SimulationConstants.TRANSPORT_COST_PER_TERRITORY
    )

    return market_price + transport_cost

def get_food_price(territories: list[Territory]) -> int:
    total_surplus = sum(get_food_surplus(t) for t in territories)
    total_shortage = sum(get_food_shortage(t) for t in territories)

    base_price = SimulationConstants.BASE_FOOD_PRICE

    if total_surplus == 0:
        # No surplus available for trade
        # This prevents division by zero in else 
        price = SimulationConstants.MAX_FOOD_PRICE
    else:
        # More shortage relative to surplus means a higher price 
        price = round(base_price * total_shortage / total_surplus)

    return max(
        SimulationConstants.MIN_FOOD_PRICE,
        min(price, SimulationConstants.MAX_FOOD_PRICE),
    )

    
def get_transport_cost(quantity: int, distance: int) -> int:
    return (
        quantity
        * distance
        * SimulationConstants.TRANSPORT_COST_PER_TERRITORY
    )


def execute_food_trade(
    territories: list[Territory],
    seller: Territory,
    buyer: Territory,
    price_per_unit: int,
) -> Trade | None:
    quantity = get_trade_quantity(seller, buyer)

    if quantity <= 0:
        return None

    distance = get_territory_distance(
        territories,
        seller.id,
        buyer.id,
    )

    if distance is None:
        return None
 
    # Total cost per unit, including transportation 
    unit_transport_cost = (
        distance * SimulationConstants.TRANSPORT_COST_PER_TERRITORY
    )

    unit_total_cost = price_per_unit + unit_transport_cost

    # Limit quantity by what the buyer can afford.
    affordable_quantity = buyer.gold // unit_total_cost

    quantity = min(quantity, affordable_quantity)

    if quantity <= 0:
        return None

    goods_cost = quantity * price_per_unit

    transport_cost = get_transport_cost(
        quantity,
        distance,
    )

    total_price = goods_cost + transport_cost

    seller.stockpile.food -= quantity
    buyer.stockpile.food += quantity

    seller.gold += goods_cost
    buyer.gold -= total_price

    return Trade(
        seller_id=seller.id,
        buyer_id=buyer.id,
        resource=Resource.FOOD,
        quantity=quantity,
        distance=distance,
        price_per_unit=price_per_unit,
        goods_cost=goods_cost,
        transport_cost=transport_cost,
        total_price=total_price,
    )


def simulate_market(territories: list[Territory]) -> list[Trade]:
    trades = []
    market_price = get_food_price(territories)

    buyers = territories.copy() 
    rng.shuffle(buyers)

    for buyer in buyers:
        sellers = [
            seller for seller in territories
            if seller.id != buyer.id
        ]

        sellers.sort(
            key=lambda seller: get_delivered_food_price(
                territories,
                seller,
                buyer,
                market_price,
            ) or float("inf")
        )
        
        for seller in sellers: 
            if get_food_shortage(buyer) <= 0:
                break

            if get_food_surplus(seller) <= 0:
                continue

            trade = execute_food_trade(
                territories,
                seller,
                buyer,
                market_price,
            )

            if trade is not None:
                trades.append(trade)

    return trades


# ==========================================
# SIMULATION
# ==========================================


def grow_population(territory: Territory) -> None:
    if get_food_shortage(territory) == 0:
        territory.pops += SimulationConstants.POPULATION_GROWTH_RATE


def decline_population(territory: Territory) -> None:
    if get_food_shortage(territory) > 0:
        territory.pops = max(
            0,
            territory.pops - SimulationConstants.POPULATION_DECLINE_RATE,
        )
        
        
def produce_food(territory: Territory) -> None:
    territory.stockpile.food += get_food_production(territory)


def consume_food(territory: Territory) -> None:
    food_needed = get_food_needed(territory)

    territory.stockpile.food = max(
        0,
        territory.stockpile.food - food_needed,
    )


def simulate_turn(
    territories: list[Territory],
    turn: int,
) -> list[Trade]:
    for territory in territories:
        produce_food(territory)

    trades = simulate_market(territories)

    for territory in territories:
        consume_food(territory)

    if turn % SimulationConstants.POPULATION_UPDATE_INTERVAL == 0:
        for territory in territories:
            if get_food_shortage(territory) > 0:
                decline_population(territory)
            else:
                grow_population(territory)

    return trades


# ==========================================
# WORLD CREATION
# ==========================================

def create_world() -> list[Territory]:
    return [
        Territory(
            id=1,
            pops=10,
            connections=[2],
            tiles=[
                Tile(resource=Resource.FOOD, production_per_turn=30)
            ],
        ),
        Territory(
            id=2,
            pops=5,
            connections=[1, 3],
            tiles=[
                Tile(resource=Resource.FOOD, production_per_turn=2)
            ],
        ),
        Territory(
            id=3,
            pops=3,
            connections=[2],
        ),
    ]


# ==========================================
# DEBUG  
# ==========================================

def print_market_summary(territories: list[Territory]) -> None:
    total_food = sum(t.stockpile.food for t in territories)
    total_surplus = sum(get_food_surplus(t) for t in territories)
    total_shortage = sum(get_food_shortage(t) for t in territories)

    print("\n--- Market Summary ---")
    print(f"Total food: {total_food}")
    print(f"Total surplus: {total_surplus}")
    print(f"Total shortage: {total_shortage}")
    print(f"Food price: {get_food_price(territories)}")


# ==========================================
# MAIN
# ==========================================

def main():
    territories = create_world()

    MAX_TURNS = 10

    for turn in range(1, MAX_TURNS + 1):
        trades = simulate_turn(territories, turn)

        print(f"\n========== TURN {turn} ==========")

        for territory in territories:
            print(territory)

        print("\n--- Trades ---")

        for index, trade in enumerate(trades, start=1):
            print(f"{index}: {trade}")

        print_market_summary(territories)


if __name__ == "__main__":
    main()
