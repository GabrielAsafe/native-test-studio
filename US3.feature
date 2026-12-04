Feature: Product inventory management

  Scenario: Manual Product Insertion
    Given I am on the inventory page
    When I click on the Insert Product button
    And I select the manual insertion option
    And I fill in the mandatory fields
    And I confirm the insertion
    Then the new product will be added to the inventory
