import random
from collections import deque
from enum import Enum
from pydantic import BaseModel, Field

rng = random.Random(42)


# ==========================================
# CONSTANTS
# ==========================================

class SimulationConstants:
    TRANSPORT_COST_PER_TERRITORY = 1
    MIN_GOLD_RESERVE = 50
    
    POPULATION_GROWTH_RATE = 1
    POPULATION_DECLINE_RATE = 1
    POPULATION_UPDATE_INTERVAL = 5

    FOOD_PER_PERSON = 2
    FOOD_RESERVE_PER_PERSON = 2

    BASE_FOOD_PRICE = 1
    MIN_FOOD_PRICE = 1
    MAX_FOOD_PRICE = 10

    FARM_UPGRADE_COST = {
        2: 50,   # Cost to reach level 2
        3: 100,  # Cost to reach level 3
    }

# ==========================================
# ENUMS
# ==========================================

class TileTerrain(Enum):
    GRASS = "grass"


# ==========================================
# MODELS
# ==========================================

class TileBonus(BaseModel):
    food: int = 0


class Infrastructure(BaseModel):
    level: int = 1


class Farm(Infrastructure):
    def get_production(self) -> int:
        production_by_level = {
            1: 5,
            2: 7,
            3: 9,
        }

        assert self.level in production_by_level 
        
        return production_by_level[self.level]

    def upgrade(self) -> bool:
        if self.level >= 3:
            return False

        self.level += 1
        return True

class Tile(BaseModel):
    terrain: TileTerrain = TileTerrain.GRASS
    bonus: TileBonus = Field(default_factory=TileBonus)
    infrastructure: Infrastructure | None = None

    def get_production(self) -> int:
        production = self.bonus.food

        if isinstance(self.infrastructure, Farm):
            production += self.infrastructure.get_production()

        return production

    def __str__(self):
        infrastructure = (
            f"{type(self.infrastructure).__name__.lower()} "
            f"(level {self.infrastructure.level})"
            if self.infrastructure
            else "no infra"
        )

        return (
            f"Tile({self.terrain.value}, "
            f"yield={self.bonus.food}, "
            f"{infrastructure}, "
            f"production={self.get_production()} food)"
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

    price_per_unit: int
    quantity: int
    goods_cost: int

    distance: int
    transport_cost: int
    
    total_price: int


# ==========================================
# PRODUCTION AND CONSUMPTION
# ==========================================

def get_food_production(territory: Territory) -> int:
    return sum(
        tile.get_production()
        for tile in territory.tiles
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
    return max(
        0,
        territory.stockpile.food - get_food_reserve(territory),
    )


def get_food_shortage(territory: Territory) -> int:
    return max(
        0,
        get_food_needed(territory) - territory.stockpile.food,
    )


def get_immediate_plus_reserve_shortage(territory: Territory) -> int:
    target_food = (
        get_food_needed(territory)
        + get_food_reserve(territory)
    )

    return max(
        0,
        target_food - territory.stockpile.food,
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
        get_immediate_plus_reserve_shortage(buyer),
    )


def get_transport_cost(distance: int) -> int:
    return (
        distance
        * SimulationConstants.TRANSPORT_COST_PER_TERRITORY
    )


def get_final_food_price(
    territories: list[Territory],
    seller: Territory,
    buyer: Territory,
    price_per_unit: int,
) -> float | None:
    distance = get_territory_distance(
        territories,
        seller.id,
        buyer.id,
    )

    if distance is None:
        return None

    quantity = get_trade_quantity(seller, buyer)

    if quantity <= 0:
        return None

    transport_cost = get_transport_cost(distance)

    total_cost = (
        quantity * price_per_unit
        + transport_cost
    )

    return total_cost / quantity


def get_food_price(territories: list[Territory]) -> int:
    total_surplus = sum(get_food_surplus(t) for t in territories)
    total_shortage = sum(
        get_immediate_plus_reserve_shortage(t)
        for t in territories
    )

    base_price = SimulationConstants.BASE_FOOD_PRICE

    scarcity_ratio = total_shortage / max(1, total_surplus)

    price = round(base_price * (1 + scarcity_ratio))

    return max(
        SimulationConstants.MIN_FOOD_PRICE,
        min(price, SimulationConstants.MAX_FOOD_PRICE),
    )


def upgrade_farm(territory: Territory, farm: Farm) -> bool:
    next_level = farm.level + 1

    upgrade_cost = SimulationConstants.FARM_UPGRADE_COST.get(next_level)

    if upgrade_cost is None:
        return False

    if territory.gold < upgrade_cost:
        return False

    if not farm.upgrade():
        return False

    territory.gold -= upgrade_cost
    return True

def get_upgradable_farms(territory: Territory) -> list[Farm]:
    return [
        tile.infrastructure
        for tile in territory.tiles
        if isinstance(tile.infrastructure, Farm)
        and tile.infrastructure.level < 3
    ]


def decide_farm_upgrade(territory: Territory) -> bool:
    if territory.stockpile.food < (
        get_food_needed(territory) + get_food_reserve(territory)
    ):
        return False

    if territory.gold < (
        SimulationConstants.MIN_GOLD_RESERVE
        + min(SimulationConstants.FARM_UPGRADE_COST.values())
    ):
        return False

    farms = get_upgradable_farms(territory)

    if not farms:
        return False

    farms.sort(key=lambda farm: farm.level)

    for farm in farms:
        if upgrade_farm(territory, farm):
            return True

    return False



def execute_food_trade(
    territories: list[Territory],
    seller: Territory,
    buyer: Territory,
    price_per_unit: int,
    max_quantity: int,
) -> Trade | None:
    quantity = min(
        max_quantity,
        get_immediate_plus_reserve_shortage(buyer),
    )

    if quantity <= 0:
        return None

    distance = get_territory_distance(
        territories,
        seller.id,
        buyer.id,
    )

    if distance is None:
        return None

    transport_cost = get_transport_cost(distance)

    affordable_quantity = max(
        0,
        (buyer.gold - transport_cost) // price_per_unit,
    )

    quantity = min(quantity, affordable_quantity)

    if quantity <= 0:
        return None

    goods_cost = quantity * price_per_unit
    total_price = goods_cost + transport_cost

    seller.stockpile.food -= quantity
    buyer.stockpile.food += quantity

    seller.gold += goods_cost
    buyer.gold -= total_price

    return Trade(
        seller_id=seller.id,
        buyer_id=buyer.id,
        quantity=quantity,
        distance=distance,
        price_per_unit=price_per_unit,
        goods_cost=goods_cost,
        transport_cost=transport_cost,
        total_price=total_price,
    )


def simulate_market(territories: list[Territory]) -> list[Trade]:
    trades = []
    price_per_unit = get_food_price(territories)

    # Snapshot the sellable food at the start of the market.
    seller_food_remaining = {
        territory.id: get_food_surplus(territory)
        for territory in territories
    }

    print("SELLABLE FOOD AT MARKET START:", seller_food_remaining)

    buyers = territories.copy()
    rng.shuffle(buyers)

    for buyer in buyers:
        sellers = [
            seller for seller in territories
            if seller.id != buyer.id
        ]

        def seller_sort_key(seller: Territory) -> float:
            delivered_price = get_final_food_price(
                territories,
                seller,
                buyer,
                price_per_unit,
            )

            if delivered_price is None:
                return float("inf")

            return delivered_price

        sellers.sort(key=seller_sort_key)

        for seller in sellers:
            if get_immediate_plus_reserve_shortage(buyer) <= 0:
                break

            remaining = seller_food_remaining[seller.id]

            if remaining <= 0:
                continue

            print(
                f"Buyer {buyer.id}, Seller {seller.id}, "
                f"Snapshot remaining: {remaining}"
            )

            trade = execute_food_trade(
                territories,
                seller,
                buyer,
                price_per_unit,
                remaining,
            )

            if trade is not None:
                trades.append(trade)
                seller_food_remaining[seller.id] -= trade.quantity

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

    total_production = sum(
        get_food_production(t)
        for t in territories
    )

    total_consumption = sum(
        get_food_needed(t)
        for t in territories
    )

    print(f"Production: {total_production}")
    print(f"Consumption: {total_consumption}")

    trades = simulate_market(territories)

    for territory in territories:
        consume_food(territory)

    if turn % SimulationConstants.POPULATION_UPDATE_INTERVAL == 0:
        for territory in territories:
            if get_food_shortage(territory) > 0:
                decline_population(territory)
            else:
                grow_population(territory)

    for territory in territories:
        decide_farm_upgrade(territory)
    
    return trades


# ==========================================
# WORLD CREATION
# ==========================================


def create_world(
    num_farms: int,
    num_territories: int,
) -> list[Territory]:

    if num_farms < 0 or num_territories <= 0:
        raise ValueError("Invalid number of farms or territories")

    territories = []

    farms_per_territory, extra_farms = divmod(
        num_farms,
        num_territories,
    )

    for i in range(num_territories):
        farm_count = farms_per_territory

        if i < extra_farms:
            farm_count += 1

        tiles = [
            Tile(infrastructure=Farm())
            for _ in range(farm_count)
        ]

        production = sum(tile.get_production() for tile in tiles)

        population = production // SimulationConstants.FOOD_PER_PERSON

        connections = []

        if num_territories > 1:
            connections = [
                (i - 1) % num_territories + 1,
                (i + 1) % num_territories + 1,
            ]
            connections = list(set(connections))

        territories.append(
            Territory(
                id=i + 1,
                pops=population,
                tiles=tiles,
                connections=connections,
            )
        )

    return territories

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
    territories = create_world(
        num_farms=6,
        num_territories=4,
    )

    MAX_TURNS = 5

    for turn in range(1, MAX_TURNS + 1):
        trades = simulate_turn(territories, turn)

        print(f"\n========== TURN {turn} ==========")

        for territory in territories:
            print(territory)

            for tile in territory.tiles:
                print(f"  {tile}")

        print("\n--- Trades ---")

        for index, trade in enumerate(trades, start=1):
            print(f"{index}: {trade}")

        print_market_summary(territories)


if __name__ == "__main__":
    main()
